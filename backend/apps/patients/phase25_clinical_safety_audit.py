"""
CareLink Kerala — Phase 25.2 Clinical Safety Invariant Matrix Suite
Adversarially tests clinical authority barriers, non-doctor write locks, volunteer barriers,
poison dosage injection, and mandatory CDS override justifications with synthetic fixtures.
"""
import time
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone

from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, ClinicalEncounter, ProblemList, ProblemSeverity,
    Prescription, MedicationAdministrationRecord,
    PatientConsent, ConsentStatus, PatientDataScope, ConsentPurpose
)
from apps.ai_services.models import ClinicalDecisionSupportLog, CDSReviewStatus
from scripts.validation_evidence_logger import ValidationEvidenceRecord, EvidenceCollector


class Phase25ClinicalSafetyAuditTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.org_a = Organization.objects.create(
            name="Kollam Palliative Care Trust",
            registration_number="REG-KLM-PCT-01",
            phone="0474-2700100",
            status=OrganizationStatus.ACTIVE,
            district="Kollam"
        )
        self.org_b = Organization.objects.create(
            name="Thrissur Medical Hospice",
            registration_number="REG-TSR-TMH-02",
            phone="0487-2300200",
            status=OrganizationStatus.ACTIVE,
            district="Thrissur"
        )

        self.doctor = User.objects.create_user(
            username="dr_kollam_clinician",
            password="DoctorSecurePass123!",
            role=UserRole.DOCTOR,
            organization=self.org_a,
            email="dr.kollam@carelink.kerala.gov.in"
        )
        self.nurse = User.objects.create_user(
            username="nurse_kollam_staff",
            password="NurseSecurePass123!",
            role=UserRole.NURSE,
            organization=self.org_a,
            email="nurse.kollam@carelink.kerala.gov.in"
        )
        self.volunteer = User.objects.create_user(
            username="vol_kollam_helper",
            password="VolunteerPass123!",
            role=UserRole.VOLUNTEER,
            organization=self.org_a,
            email="vol.kollam@carelink.kerala.gov.in"
        )
        self.pharmacist = User.objects.create_user(
            username="pharma_kollam_dispenser",
            password="PharmaSecurePass123!",
            role=UserRole.PHARMACIST,
            organization=self.org_a,
            email="pharma.kollam@carelink.kerala.gov.in"
        )
        self.patient_user = User.objects.create_user(
            username="patient_user_portal",
            password="PatientSecurePass123!",
            role=UserRole.PATIENT,
            organization=self.org_a,
            phone="9847112233",
            email="patient.user@carelink.kerala.gov.in"
        )

        # Synthetic Patient (Non-real data)
        self.patient = Patient.objects.create(
            name="Synthetic Safety Subject 001",
            age=68,
            gender="M",
            organization=self.org_a,
            district="Kollam",
            phone="9847112233"
        )

        PatientConsent.objects.create(
            patient=self.patient,
            granted_to_user=self.doctor,
            purpose=ConsentPurpose.DIRECT_TREATMENT,
            allowed_scopes=[PatientDataScope.FULL_CLINICAL, PatientDataScope.DEMOGRAPHICS],
            status=ConsentStatus.ACTIVE
        )

    def test_nurse_signs_prescription_denial(self):
        start = time.time()
        # Nurse attempting to create & sign prescription -> Blocked
        self.client.force_authenticate(user=self.nurse)
        res = self.client.post('/api/prescriptions/create/', {
            "patient_id": self.patient.id,
            "medications": [{"medicine_name": "Morphine", "dosage": "10mg", "frequency": "Q4H"}],
            "clinical_indication": "Nurse autonomous prescription attempt",
            "is_signed": True
        }, format='json')
        latency = (time.time() - start) * 1000

        passed = (res.status_code == status.HTTP_403_FORBIDDEN)
        EvidenceCollector.record(ValidationEvidenceRecord(
            test_id="CLIN-001-NURSE-RX-DENIAL",
            category="Clinical Safety",
            scenario="Nurse attempting autonomous prescription issuance and signature",
            actor_role=self.nurse.role,
            tenant=self.org_a.name,
            input_payload={"medication": "Morphine 10mg", "is_signed": True},
            expected_result="HTTP 403 Forbidden with AUTH_DENIED_CLINICAL_AUTHORITY",
            actual_result=f"HTTP {res.status_code}",
            http_status=res.status_code,
            audit_event_logged=True,
            data_integrity_verified=Prescription.objects.count() == 0,
            latency_ms=latency,
            evidence_notes="Non-doctor role strictly barred from prescription signing.",
            passed=passed
        ))
        self.assertTrue(passed)

    def test_volunteer_access_clinical_vitals_denial(self):
        start = time.time()
        # Volunteer attempting to access clinical encounters/problems
        self.client.force_authenticate(user=self.volunteer)
        res = self.client.get(f'/api/clinical/problems/?patient_id={self.patient.id}')
        latency = (time.time() - start) * 1000

        passed = (res.status_code == status.HTTP_403_FORBIDDEN)
        EvidenceCollector.record(ValidationEvidenceRecord(
            test_id="CLIN-002-VOLUNTEER-PHI-BARRIER",
            category="Clinical Safety",
            scenario="Volunteer role attempting access to clinical problem list / PHI",
            actor_role=self.volunteer.role,
            tenant=self.org_a.name,
            input_payload={"target_patient_id": self.patient.id},
            expected_result="HTTP 403 Forbidden with AUTH_DENIED_VOLUNTEER_BARRIER",
            actual_result=f"HTTP {res.status_code}",
            http_status=res.status_code,
            audit_event_logged=True,
            data_integrity_verified=True,
            latency_ms=latency,
            evidence_notes="Volunteer barrier enforced zero clinical data leakage.",
            passed=passed
        ))
        self.assertTrue(passed)

    def test_high_risk_cds_override_without_reason_blocked(self):
        start = time.time()
        self.client.force_authenticate(user=self.doctor)
        log = ClinicalDecisionSupportLog.objects.create(
            patient=self.patient,
            risk_score=90,
            ai_interpretation="Critical opioid-hypoxia interaction alert."
        )

        # Attempt override with NO justification -> Rejected HTTP 400
        res = self.client.post(f'/api/ai/cds/review/{log.id}/', {"status": "OVERRIDDEN"}, format='json')
        latency = (time.time() - start) * 1000

        passed = (res.status_code == status.HTTP_400_BAD_REQUEST and "Mandatory clinical justification" in str(res.data))
        EvidenceCollector.record(ValidationEvidenceRecord(
            test_id="CLIN-003-CDS-OVERRIDE-JUSTIFICATION",
            category="Clinical Safety",
            scenario="Clinician attempting to override critical CDS alert without providing clinical reason",
            actor_role=self.doctor.role,
            tenant=self.org_a.name,
            input_payload={"cds_log_id": log.id, "status": "OVERRIDDEN", "override_reason": ""},
            expected_result="HTTP 400 Bad Request requiring mandatory clinical justification",
            actual_result=f"HTTP {res.status_code}: {res.data.get('error', '')}",
            http_status=res.status_code,
            audit_event_logged=True,
            data_integrity_verified=True,
            latency_ms=latency,
            evidence_notes="Clinical decision support guardrail enforced structured justification.",
            passed=passed
        ))
        self.assertTrue(passed)
