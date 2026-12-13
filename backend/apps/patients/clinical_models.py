from django.db import models
from django.conf import settings
from apps.organizations.models import Organization
from apps.patients.models import Patient, Prescription

class EncounterType(models.TextChoices):
    HOME_VISIT = 'HOME_VISIT', 'Palliative Home Visit'
    FACILITY_CONSULT = 'FACILITY_CONSULT', 'Outpatient Facility Consultation'
    EMERGENCY_TRIAGE = 'EMERGENCY_TRIAGE', 'Emergency Triage Encounter'
    TELEHEALTH = 'TELEHEALTH', 'Tele-Consultation'


class EncounterStatus(models.TextChoices):
    SCHEDULED = 'SCHEDULED', 'Scheduled'
    IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
    COMPLETED = 'COMPLETED', 'Completed'
    CANCELLED = 'CANCELLED', 'Cancelled'


class ClinicalEncounter(models.Model):
    """
    Formal clinical encounter recording real-time care provided to a patient.
    """
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='clinical_encounters')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='clinical_encounters')
    clinician = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='conducted_encounters')
    encounter_type = models.CharField(max_length=30, choices=EncounterType.choices, default=EncounterType.HOME_VISIT)
    encounter_status = models.CharField(max_length=20, choices=EncounterStatus.choices, default=EncounterStatus.IN_PROGRESS)
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)
    chief_complaint = models.TextField(blank=True, default='')
    clinical_assessment_notes = models.TextField(blank=True, default='')
    treatment_administered = models.TextField(blank=True, default='')
    vitals_summary = models.JSONField(default=dict, blank=True)
    follow_up_recommendation = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.encounter_type} for {self.patient.name} ({self.encounter_status})"


class ProblemSeverity(models.TextChoices):
    MILD = 'MILD', 'Mild'
    MODERATE = 'MODERATE', 'Moderate'
    SEVERE = 'SEVERE', 'Severe'
    LIFE_LIMITING = 'LIFE_LIMITING', 'Life Limiting / Terminal'


class ClinicalStatus(models.TextChoices):
    ACTIVE = 'ACTIVE', 'Active Condition'
    RESOLVED = 'RESOLVED', 'Resolved'
    RECURRENCE = 'RECURRENCE', 'Recurrence'
    CHRONIC = 'CHRONIC', 'Chronic Maintenance'


class ProblemList(models.Model):
    """
    Longitudinal problem list and formal diagnosis entries for clinical record continuity.
    """
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='problem_list')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='problem_list_entries')
    diagnosed_by_doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='diagnosed_problems')
    icd10_code = models.CharField(max_length=20, blank=True, default='R69')
    condition_name = models.CharField(max_length=255)
    severity = models.CharField(max_length=20, choices=ProblemSeverity.choices, default=ProblemSeverity.MODERATE)
    clinical_status = models.CharField(max_length=20, choices=ClinicalStatus.choices, default=ClinicalStatus.ACTIVE)
    notes = models.TextField(blank=True, default='')
    diagnosed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-diagnosed_at']

    def __str__(self):
        return f"{self.condition_name} ({self.icd10_code}) - {self.clinical_status}"


class MedicationRoute(models.TextChoices):
    ORAL = 'ORAL', 'Oral (PO)'
    IV = 'IV', 'Intravenous (IV)'
    SC = 'SC', 'Subcutaneous (SC)'
    TRANSDERMAL = 'TRANSDERMAL', 'Transdermal Patch'
    RECTAL = 'RECTAL', 'Rectal (PR)'
    SUBLINGUAL = 'SUBLINGUAL', 'Sublingual (SL)'


class MedicationAdministrationRecord(models.Model):
    """
    MAR entry confirming nurse administration of prescribed medication in the field or facility.
    """
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='mar_records')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='mar_records')
    prescription = models.ForeignKey(Prescription, on_delete=models.SET_NULL, null=True, blank=True, related_name='administrations')
    administered_by_nurse = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='administered_medications')
    medication_name = models.CharField(max_length=200)
    dose_administered = models.CharField(max_length=100)
    route = models.CharField(max_length=20, choices=MedicationRoute.choices, default=MedicationRoute.ORAL)
    administered_at = models.DateTimeField(auto_now_add=True)
    adverse_reaction_noted = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['-administered_at']

    def __str__(self):
        return f"{self.medication_name} {self.dose_administered} given to {self.patient.name}"


class ReferralUrgency(models.TextChoices):
    ROUTINE = 'ROUTINE', 'Routine Palliative'
    URGENT = 'URGENT', 'Urgent Specialist Review'
    EMERGENCY = 'EMERGENCY', 'Immediate Emergency Transfer'


class ReferralStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending Intake Review'
    ACCEPTED = 'ACCEPTED', 'Accepted by Facility'
    REJECTED = 'REJECTED', 'Rejected / Capacity Full'
    COMPLETED = 'COMPLETED', 'Consultation Completed'


class ClinicalReferral(models.Model):
    """
    Inter-organization clinical referral tracking for advanced palliative care or acute stabilization.
    """
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='referrals')
    from_organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='outgoing_referrals')
    to_organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='incoming_referrals')
    referring_doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_referrals')
    specialty = models.CharField(max_length=100, default='Palliative Oncology')
    urgency = models.CharField(max_length=20, choices=ReferralUrgency.choices, default=ReferralUrgency.ROUTINE)
    clinical_summary = models.TextField()
    referral_status = models.CharField(max_length=20, choices=ReferralStatus.choices, default=ReferralStatus.PENDING)
    response_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Referral for {self.patient.name} from {self.from_organization.name} to {self.to_organization.name} ({self.referral_status})"
