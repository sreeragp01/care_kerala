import json
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, VitalsReading, MedicationPlan, Prescription,
    ClinicalEncounter, EncounterType, EncounterStatus,
    ProblemList, ProblemSeverity, ClinicalStatus,
    PatientConsent, ConsentStatus, PatientDataScope, ConsentPurpose
)

class Phase22FHIRInteroperabilityTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.org = Organization.objects.create(
            name="Trivandrum Regional Cancer Centre",
            registration_number="REG-TVM-RCC-01",
            phone="0471-2522200",
            status=OrganizationStatus.ACTIVE,
            district="Thiruvananthapuram"
        )

        self.doctor = User.objects.create_user(
            username="dr_santhosh",
            password="SecurePassword123!",
            role=UserRole.DOCTOR,
            organization=self.org,
            email="dr.santhosh@carelink.kerala.gov.in"
        )

        self.patient = Patient.objects.create(
            name="Radhakrishnan Pillai",
            age=72,
            gender="M",
            organization=self.org,
            district="Thiruvananthapuram",
            phone="9847123456",
            address="Pattom, Thiruvananthapuram",
            emergency_contact_name="Gopal Pillai (Son)",
            emergency_contact_phone="9847654321"
        )

        # Grant Consent for Direct Care
        PatientConsent.objects.create(
            patient=self.patient,
            granted_to_user=self.doctor,
            purpose=ConsentPurpose.DIRECT_TREATMENT,
            allowed_scopes=[PatientDataScope.FULL_CLINICAL, PatientDataScope.DEMOGRAPHICS],
            status=ConsentStatus.ACTIVE,
            valid_until=timezone.now() + timezone.timedelta(days=365)
        )

        # Add Vitals
        VitalsReading.objects.create(
            patient=self.patient,
            recorded_by=self.doctor,
            bp="125/82",
            pulse=76,
            spo2=98,
            pain_scale=4
        )

        # Add Diagnosis (ProblemList)
        ProblemList.objects.create(
            patient=self.patient,
            organization=self.org,
            diagnosed_by_doctor=self.doctor,
            condition_name="Malignant neoplasm of prostate",
            icd10_code="C61",
            severity=ProblemSeverity.MODERATE,
            clinical_status=ClinicalStatus.ACTIVE
        )

        # Add Clinical Encounter
        ClinicalEncounter.objects.create(
            patient=self.patient,
            organization=self.org,
            clinician=self.doctor,
            encounter_type=EncounterType.FACILITY_CONSULT,
            encounter_status=EncounterStatus.COMPLETED,
            chief_complaint="Follow-up hormonal therapy assessment",
            treatment_administered="Reviewed PSA trends and analgesic dosage.",
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now()
        )

        # Add Prescription
        Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor,
            medications=[{
                "medicine_name": "Bicalutamide",
                "dosage": "50mg",
                "frequency": "ONCE_DAILY",
                "route": "ORAL",
                "duration_days": 30,
                "instructions": "Take after morning meal daily."
            }],
            clinical_indication="Prostate cancer hormone suppression",
            status="ACTIVE",
            is_signed=True
        )

    def test_fhir_patient_resource_export(self):
        self.client.force_authenticate(user=self.doctor)
        res = self.client.get(f'/api/patients/{self.patient.id}/fhir/Patient/?purpose=DIRECT_TREATMENT')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["resourceType"], "Patient")
        self.assertEqual(res.data["name"][0]["text"], "Radhakrishnan Pillai")
        self.assertEqual(res.data["gender"], "male")
        self.assertEqual(res.data["telecom"][0]["value"], "9847123456")
        self.assertEqual(res.data["managingOrganization"]["display"], "Trivandrum Regional Cancer Centre")

    def test_fhir_complete_everything_bundle_export(self):
        self.client.force_authenticate(user=self.doctor)
        res = self.client.get(f'/api/patients/{self.patient.id}/fhir/?purpose=DIRECT_TREATMENT')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["resourceType"], "Bundle")
        self.assertEqual(res.data["type"], "collection")
        
        entries = res.data["entry"]
        resource_types = [e["resource"]["resourceType"] for e in entries]

        self.assertIn("Patient", resource_types)
        self.assertIn("Observation", resource_types)
        self.assertIn("Condition", resource_types)
        self.assertIn("Encounter", resource_types)
        self.assertIn("MedicationRequest", resource_types)

        # Verify Condition ICD-10 coding
        condition_entry = next(e["resource"] for e in entries if e["resource"]["resourceType"] == "Condition")
        self.assertEqual(condition_entry["code"]["coding"][0]["code"], "C61")
        self.assertEqual(condition_entry["code"]["coding"][0]["display"], "Malignant neoplasm of prostate")

        # Verify Encounter details
        encounter_entry = next(e["resource"] for e in entries if e["resource"]["resourceType"] == "Encounter")
        self.assertEqual(encounter_entry["status"], "finished")
        self.assertEqual(encounter_entry["reasonCode"][0]["text"], "Follow-up hormonal therapy assessment")

    def test_fhir_unauthenticated_denial(self):
        res = self.client.get(f'/api/patients/{self.patient.id}/fhir/')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
