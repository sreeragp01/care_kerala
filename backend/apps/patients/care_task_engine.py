from django.utils import timezone
from datetime import timedelta
from typing import Optional
from apps.patients.models import Patient, CareTask, CareTaskType, CareTaskPriority, CareTaskStatus
from apps.authentication.models import User, UserRole

class CareTaskEngine:
    """
    Automated CareTask Engine that triggers operational workflows across CareLink Kerala.
    Converts clinical & operational events into actionable tasks for nurses, doctors, coordinators, and volunteers.
    """

    @classmethod
    def trigger_patient_registration_task(
        cls,
        patient: Patient,
        created_by: Optional[User] = None
    ) -> CareTask:
        """
        Triggers baseline palliative care assessment task upon patient onboarding.
        """
        task = CareTask.objects.create(
            patient=patient,
            organization=patient.organization,
            task_type=CareTaskType.ASSESSMENT,
            title=f"Initial Palliative Assessment: {patient.name}",
            description=f"Conduct baseline clinical & socio-demographic assessment for new patient {patient.name} ({patient.patient_id_code}).",
            priority=CareTaskPriority.HIGH,
            status=CareTaskStatus.PENDING,
            assigned_to_role=UserRole.NURSE,
            created_by=created_by,
            due_date=timezone.now() + timedelta(days=2)
        )
        return task

    @classmethod
    def trigger_abnormal_vitals_task(
        cls,
        patient: Patient,
        vital_name: str,
        value: str,
        threshold: str,
        created_by: Optional[User] = None
    ) -> CareTask:
        """
        Triggers critical clinical review task when patient vitals breach safe thresholds.
        """
        task = CareTask.objects.create(
            patient=patient,
            organization=patient.organization,
            task_type=CareTaskType.DOCTOR_REVIEW,
            title=f"CRITICAL VITALS ALERT: {vital_name} = {value} ({patient.name})",
            description=(
                f"Abnormal {vital_name} recorded ({value}, threshold: {threshold}) for patient {patient.name} "
                f"(ID: {patient.patient_id_code}, Diagnosis: {patient.diagnosis}). Immediate clinical doctor review required."
            ),
            priority=CareTaskPriority.CRITICAL,
            status=CareTaskStatus.ESCALATED,
            is_escalated=True,
            escalation_reason=f"Automated trigger: Critical vitals threshold breached ({vital_name}: {value} vs {threshold})",
            assigned_to_role=UserRole.DOCTOR,
            created_by=created_by,
            due_date=timezone.now() + timedelta(hours=4)
        )
        return task

    @classmethod
    def trigger_missed_visit_task(
        cls,
        patient: Patient,
        scheduled_date_str: str = "",
        created_by: Optional[User] = None
    ) -> CareTask:
        """
        Triggers caregiver callback task when a scheduled palliative home visit is missed or overdue.
        """
        task = CareTask.objects.create(
            patient=patient,
            organization=patient.organization,
            task_type=CareTaskType.CAREGIVER_CALLBACK,
            title=f"Follow-up on Missed Home Visit: {patient.name}",
            description=(
                f"Scheduled home visit on {scheduled_date_str or 'recently'} was missed or unconfirmed. "
                f"Contact caregiver {patient.emergency_contact_name} ({patient.emergency_contact_phone}) to check status and reschedule."
            ),
            priority=CareTaskPriority.HIGH,
            status=CareTaskStatus.PENDING,
            assigned_to_role=UserRole.CARE_COORDINATOR,
            created_by=created_by,
            due_date=timezone.now() + timedelta(days=1)
        )
        return task

    @classmethod
    def trigger_prescription_task(
        cls,
        patient: Patient,
        prescription_id: int,
        medication_summary: str = "",
        created_by: Optional[User] = None
    ) -> CareTask:
        """
        Triggers medication follow-up / dispensing task for newly signed prescriptions.
        """
        task = CareTask.objects.create(
            patient=patient,
            organization=patient.organization,
            task_type=CareTaskType.MEDICATION_FOLLOWUP,
            title=f"Medication Dispensing & Adherence: {patient.name}",
            description=f"Prescription #{prescription_id} issued ({medication_summary}). Coordinate medication dispensing and verify patient adherence instructions.",
            priority=CareTaskPriority.MEDIUM,
            status=CareTaskStatus.PENDING,
            assigned_to_role=UserRole.PHARMACIST,
            created_by=created_by,
            due_date=timezone.now() + timedelta(days=3)
        )
        return task
