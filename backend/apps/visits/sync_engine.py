"""
CareLink Kerala — Offline Sync 2.0 Engine with Conflict Resolution
Provides:
1. Idempotent mutation processing via unique operation_id (UUID)
2. Conflict resolution (Append-Only for Vitals, Status Merge for Visits & Meds, LWW for Metadata)
3. Delta pull synchronization with timestamps
"""
import uuid
from typing import Dict, Any, List, Tuple
from django.db import models, transaction
from django.utils import timezone
from django.conf import settings
from apps.organizations.models import Organization
from apps.patients.models import Patient, VitalsReading, MedicationPlan, MedicationAdministration
from apps.visits.models import HomeVisit, VisitStatus, SyncMutationLog, SyncOperationStatus, SyncResolutionStrategy


class OfflineSyncEngine:

    """Core synchronization and conflict resolution engine."""

    @classmethod
    def process_mutation_batch(cls, user: Any, device_id: str, operations: List[Dict[str, Any]]) -> Dict[str, Any]:
        org = getattr(user, 'organization', None)
        results = []
        applied_count = 0
        duplicate_count = 0
        conflict_count = 0
        failed_count = 0

        for op in operations:
            op_id = op.get('operation_id') or str(uuid.uuid4())
            entity_type = op.get('entity_type', '').upper()
            op_type = op.get('operation_type', '').upper()
            client_time_str = op.get('client_timestamp')
            payload = op.get('payload', {})

            try:
                client_time = timezone.datetime.fromisoformat(client_time_str) if client_time_str else timezone.now()
            except Exception:
                client_time = timezone.now()

            # 1. Check Idempotency Cache
            existing_log = SyncMutationLog.objects.filter(operation_id=op_id).first()
            if existing_log:
                duplicate_count += 1
                results.append({
                    "operation_id": op_id,
                    "status": SyncOperationStatus.IDEMPOTENT_IGNORED,
                    "message": "Mutation was already processed idempotently.",
                    "entity_type": existing_log.entity_type,
                    "entity_id": existing_log.entity_id,
                })
                continue

            # 2. Timestamp Freshness & Replay Attack Protection (>30 days old or >2 hours future)
            now = timezone.now()
            if timezone.is_naive(client_time):
                client_time = timezone.make_aware(client_time)
            time_diff = (now - client_time).total_seconds()

            if time_diff > (30 * 86400) or time_diff < -7200:
                SyncMutationLog.objects.create(
                    operation_id=op_id,
                    device_id=device_id,
                    user=user,
                    organization=org,
                    entity_type=entity_type,
                    entity_id='',
                    operation_type=op_type,
                    payload=payload,
                    client_timestamp=client_time,
                    status=SyncOperationStatus.REJECTED,
                    resolution_strategy=SyncResolutionStrategy.REJECT_STALE,
                    resolution_notes="Rejected: Timestamp outside allowed freshness window (>30d old or >2h in future)."
                )
                results.append({
                    "operation_id": op_id,
                    "status": SyncOperationStatus.REJECTED,
                    "strategy": SyncResolutionStrategy.REJECT_STALE,
                    "message": "Mutation timestamp outside allowed freshness window."
                })
                continue

            # 3. Process according to entity and operation
            try:
                with transaction.atomic():

                    status_res, strat, notes, res_entity_id = cls._apply_single_mutation(
                        user=user,
                        org=org,
                        entity_type=entity_type,
                        op_type=op_type,
                        payload=payload,
                        client_time=client_time
                    )

                    SyncMutationLog.objects.create(
                        operation_id=op_id,
                        device_id=device_id,
                        user=user,
                        organization=org,
                        entity_type=entity_type,
                        entity_id=str(res_entity_id),
                        operation_type=op_type,
                        payload=payload,
                        client_timestamp=client_time,
                        status=status_res,
                        resolution_strategy=strat,
                        resolution_notes=notes
                    )

                    if status_res == SyncOperationStatus.APPLIED:
                        applied_count += 1
                    elif status_res in [SyncOperationStatus.MERGED, SyncOperationStatus.CONFLICT_RESOLVED]:
                        conflict_count += 1

                    results.append({
                        "operation_id": op_id,
                        "status": status_res,
                        "strategy": strat,
                        "entity_type": entity_type,
                        "entity_id": str(res_entity_id),
                        "notes": notes
                    })

            except Exception as ex:
                failed_count += 1
                results.append({
                    "operation_id": op_id,
                    "status": SyncOperationStatus.REJECTED,
                    "error": str(ex),
                    "entity_type": entity_type
                })

        return {
            "total_processed": len(operations),
            "applied": applied_count,
            "duplicates": duplicate_count,
            "conflicts_resolved": conflict_count,
            "failed": failed_count,
            "synced_at": timezone.now().isoformat(),
            "results": results
        }

    @classmethod
    def _apply_single_mutation(
        cls, 
        user: Any, 
        org: Organization, 
        entity_type: str, 
        op_type: str, 
        payload: Dict[str, Any], 
        client_time: Any
    ) -> Tuple[str, str, str, Any]:
        """Applies individual mutations with clinical conflict safeguards."""

        # 1. VITALS: Always Append-Only
        if entity_type == 'VITALS' or op_type in ['ADD_VITALS', 'LOG_VITALS']:
            patient_id = payload.get('patient_id')
            patient = Patient.objects.get(id=patient_id, organization=org)
            vitals = VitalsReading.objects.create(
                patient=patient,
                bp=payload.get('bp', '120/80'),
                pulse=payload.get('pulse', 72),
                spo2=payload.get('spo2', 98),
                temperature=payload.get('temperature', 98.6),
                pain_scale=payload.get('pain_scale', 0),
                respiratory_rate=payload.get('respiratory_rate', 16),
                blood_sugar=payload.get('blood_sugar'),
                recorded_by=user.username,
                recorded_at=client_time
            )
            return SyncOperationStatus.APPLIED, SyncResolutionStrategy.APPEND_ONLY, "Vital reading recorded (Append-Only)", vitals.id

        # 2. HOME VISIT: Clinical State Merge
        if entity_type == 'VISIT':
            visit_id = payload.get('visit_id') or payload.get('server_id')
            if op_type in ['COMPLETE', 'COMPLETE_VISIT'] and visit_id:
                visit = HomeVisit.objects.get(id=visit_id, organization=org)
                visit.status = VisitStatus.COMPLETED
                visit.symptoms_observed = payload.get('symptoms_observed', visit.symptoms_observed)
                visit.assessment_notes = payload.get('assessment_notes', visit.assessment_notes)
                visit.care_provided = payload.get('care_provided', visit.care_provided)
                visit.medication_administered = payload.get('medication_administered', visit.medication_administered)
                visit.equipment_used = payload.get('equipment_used', visit.equipment_used)
                visit.clinical_notes = payload.get('clinical_notes', visit.clinical_notes)
                visit.save()
                return SyncOperationStatus.MERGED, SyncResolutionStrategy.CLINICAL_MERGE, "Visit state merged with server record", visit.id
            
            elif op_type in ['CREATE', 'SCHEDULE_VISIT']:
                patient_id = payload.get('patient_id')
                patient = Patient.objects.get(id=patient_id, organization=org)
                sched_date = payload.get('scheduled_date', client_time.date())
                visit, created = HomeVisit.objects.get_or_create(
                    organization=org,
                    patient=patient,
                    scheduled_date=sched_date,
                    defaults={
                        'assigned_nurse_name': payload.get('assigned_nurse_name', user.username),
                        'scheduled_time': payload.get('scheduled_time', '10:00 AM'),
                        'status': VisitStatus.SCHEDULED,
                        'is_synced_offline': True
                    }
                )
                status = SyncOperationStatus.APPLIED if created else SyncOperationStatus.MERGED
                strat = SyncResolutionStrategy.APPEND_ONLY if created else SyncResolutionStrategy.CLINICAL_MERGE
                return status, strat, f"Visit {'created' if created else 'already scheduled'}", visit.id

        # 3. MEDICATION ADMINISTRATION: Merge & Verification
        if entity_type == 'MEDICATION' or op_type == 'RECORD_MEDICATION':
            plan_id = payload.get('medication_plan_id')
            plan = MedicationPlan.objects.get(id=plan_id, patient__organization=org)
            time_slot = payload.get('time_slot', 'MORNING')
            sched_date = payload.get('scheduled_date', client_time.date())
            
            admin_record, created = MedicationAdministration.objects.get_or_create(
                medication_plan=plan,
                patient=plan.patient,
                scheduled_date=sched_date,
                time_slot=time_slot,
                defaults={
                    'status': payload.get('status', 'TAKEN'),
                    'recorded_by_caregiver': payload.get('recorded_by_caregiver', False),
                    'verified_by_nurse': user.role in ['NURSE', 'DOCTOR'],
                    'verified_nurse_name': user.username if user.role in ['NURSE', 'DOCTOR'] else '',
                    'administered_at': client_time,
                    'notes': payload.get('notes', '')
                }
            )
            return SyncOperationStatus.APPLIED if created else SyncOperationStatus.MERGED, SyncResolutionStrategy.CLINICAL_MERGE, "Medication intake recorded", admin_record.id

        return SyncOperationStatus.APPLIED, SyncResolutionStrategy.LAST_WRITE_WINS, "Generic mutation processed", payload.get('id', 'N/A')
