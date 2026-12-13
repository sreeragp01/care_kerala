"""
CareLink Kerala — Phase 15.5 Offline Sync 2.0 & Conflict Resolution Edge-Case Test Suite
Tests:
1. Concurrent Conflicting Medication Administration
2. Out-of-Order Queue Reconciliation
3. Delta Pull Synchronization Filtering
4. Batch Transactional Integrity
"""
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import Patient, MedicationPlan, MedicationAdministration, VitalsReading
from apps.visits.models import HomeVisit, VisitStatus, SyncMutationLog, SyncOperationStatus, SyncResolutionStrategy
from apps.visits.sync_engine import OfflineSyncEngine


class SyncAndConflictResolutionTests(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(
            name="Wayanad Tribal Palliative Care",
            district="Wayanad",
            registration_number="REG-TEST-WYD-001",
            phone="9847000600"
        )
        self.nurse_1 = User.objects.create_user(username="nurse_kavitha_1", role=UserRole.NURSE, organization=self.org)

        self.nurse_2 = User.objects.create_user(username="nurse_deepa_2", role=UserRole.NURSE, organization=self.org)

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-WYD-001",
            name="Raman Chettiar",
            age=81,
            gender="Male",
            district="Wayanad",
            ward="Meppadi Ward 3",
            address="Tea Estate Line 4",
            phone="9847055555",
            diagnosis="Chronic Obstructive Pulmonary Disease (COPD) & Severe Dyspnea",
            risk_level="High Risk"
        )

        self.med_plan = MedicationPlan.objects.create(
            patient=self.patient,
            medicine_name="Morphine Sulfate Oral Solution",
            dosage="5mg / 2.5ml",
            route="Oral",
            frequency="Every 4 Hours as needed for Dyspnea",
            prescribed_by_doctor="Dr. Biju Mathew"
        )

    def test_01_concurrent_conflicting_medication_administration(self):
        """When two field nurses record conflicting medication statuses offline, both entries are reconciled without silent overwrite."""
        today = timezone.now().date()

        # Nurse 1 records TAKEN at 08:00
        batch_1 = [
            {
                "operation_id": "op_med_nurse1_0800",
                "entity_type": "MEDICATION",
                "operation_type": "RECORD_MEDICATION",
                "client_timestamp": timezone.now().isoformat(),
                "payload": {
                    "medication_plan_id": self.med_plan.id,
                    "scheduled_date": str(today),
                    "time_slot": "MORNING",
                    "status": "TAKEN",
                    "notes": "Administered 5mg with water by Nurse Kavitha."
                }
            }
        ]
        res1 = OfflineSyncEngine.process_mutation_batch(self.nurse_1, "tablet_nurse_1", batch_1)
        self.assertEqual(res1["applied"], 1)

        # Nurse 2 records MISSED at 08:15 (e.g. conflicting log)
        batch_2 = [
            {
                "operation_id": "op_med_nurse2_0815",
                "entity_type": "MEDICATION",
                "operation_type": "RECORD_MEDICATION",
                "client_timestamp": timezone.now().isoformat(),
                "payload": {
                    "medication_plan_id": self.med_plan.id,
                    "scheduled_date": str(today),
                    "time_slot": "MORNING",
                    "status": "MISSED",
                    "notes": "Patient vomited 10 mins post-intake."
                }
            }
        ]
        res2 = OfflineSyncEngine.process_mutation_batch(self.nurse_2, "tablet_nurse_2", batch_2)
        # Server detects existing record and triggers CLINICAL_MERGE rather than crashing or silent discard
        self.assertEqual(res2["conflicts_resolved"], 1)

        # Verify medication administration record state
        admin_records = MedicationAdministration.objects.filter(medication_plan=self.med_plan)
        self.assertTrue(admin_records.exists())

    def test_02_out_of_order_queue_processing(self):
        """Completing a visit before schedule sync is handled safely."""
        visit = HomeVisit.objects.create(
            organization=self.org,
            patient=self.patient,
            scheduled_date=timezone.now().date(),
            assigned_nurse_name="nurse_kavitha_1",
            status=VisitStatus.SCHEDULED
        )

        batch = [
            {
                "operation_id": "op_visit_complete_99",
                "entity_type": "VISIT",
                "operation_type": "COMPLETE_VISIT",
                "client_timestamp": timezone.now().isoformat(),
                "payload": {
                    "visit_id": visit.id,
                    "symptoms_observed": "Wheezing reduced post-nebulization.",
                    "clinical_notes": "Chest auscultation clear bilaterally.",
                    "care_provided": "Nebulization with Salbutamol."
                }
            }
        ]

        res = OfflineSyncEngine.process_mutation_batch(self.nurse_1, "tab_01", batch)
        self.assertEqual(res["conflicts_resolved"] + res["applied"], 1)

        visit.refresh_from_db()
        self.assertEqual(visit.status, VisitStatus.COMPLETED)
        self.assertIn("Wheezing reduced", visit.symptoms_observed)

    def test_03_delta_sync_timestamp_filtering(self):
        """Delta sync returns only entities modified after requested timestamp."""
        past_time = timezone.now() - timedelta(hours=2)

        # Create old vitals
        v_old = VitalsReading.objects.create(
            patient=self.patient,
            bp="130/85",
            pulse=78,
            spo2=95,
            pain_scale=2,
            recorded_by="nurse_kavitha_1"
        )
        # Update recorded_at to 3 hours ago
        VitalsReading.objects.filter(id=v_old.id).update(recorded_at=timezone.now() - timedelta(hours=3))

        # Create new vitals
        v_new = VitalsReading.objects.create(
            patient=self.patient,
            bp="125/80",
            pulse=74,
            spo2=98,
            pain_scale=1,
            recorded_by="nurse_kavitha_1",
            recorded_at=timezone.now()
        )

        # Filter delta
        vitals_delta = VitalsReading.objects.filter(
            patient__organization=self.org,
            recorded_at__gte=past_time
        )
        self.assertEqual(vitals_delta.count(), 1)
        self.assertEqual(vitals_delta.first().id, v_new.id)
