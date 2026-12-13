import json
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import User, UserRole
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, ClinicalEncounter, EncounterType, EncounterStatus,
    ProblemList, ProblemSeverity, ClinicalStatus,
    MedicationAdministrationRecord, MedicationRoute,
    ClinicalReferral, ReferralUrgency, ReferralStatus
)

class Phase19ClinicalWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Create Orgs
        self.org_a = Organization.objects.create(
            name="Ernakulam General Hospital",
            registration_number="REG-EKM-GH-001",
            phone="0484-2300001",
            status=OrganizationStatus.ACTIVE,
            district="Ernakulam"
        )
        self.org_b = Organization.objects.create(
            name="Kozhikode District Palliative Care",
            registration_number="REG-KKD-PC-002",
            phone="0495-2300002",
            status=OrganizationStatus.ACTIVE,
            district="Kozhikode"
        )

        # Create Users
        self.doctor_a = User.objects.create_user(
            username="dr_menon",
            password="SecurePassword123!",
            role=UserRole.DOCTOR,
            organization=self.org_a,
            email="dr.menon@carelink.kerala.gov.in"
        )
        self.nurse_a = User.objects.create_user(
            username="nurse_geetha",
            password="SecurePassword123!",
            role=UserRole.NURSE,
            organization=self.org_a,
            email="nurse.geetha@carelink.kerala.gov.in"
        )
        self.volunteer_a = User.objects.create_user(
            username="vol_rahul",
            password="SecurePassword123!",
            role=UserRole.VOLUNTEER,
            organization=self.org_a,
            email="vol.rahul@carelink.kerala.gov.in"
        )
        self.doctor_b = User.objects.create_user(
            username="dr_babu",
            password="SecurePassword123!",
            role=UserRole.DOCTOR,
            organization=self.org_b,
            email="dr.babu@carelink.kerala.gov.in"
        )

        # Create Patient in Org A
        self.patient_a = Patient.objects.create(
            name="Kumaran Nair",
            age=68,
            gender="M",
            organization=self.org_a,
            district="Ernakulam",
            phone="9847000001",
            address="Aluva, Ernakulam"
        )

    def test_encounter_creation_and_completion(self):
        self.client.force_authenticate(user=self.doctor_a)
        payload = {
            "patient_id": self.patient_a.id,
            "encounter_type": EncounterType.HOME_VISIT,
            "chief_complaint": "Severe breakthrough pain and shortness of breath",
            "clinical_assessment_notes": "Patient in palliative Stage IV lung carcinoma.",
            "vitals_summary": {"bp": "130/80", "pulse": 88, "spo2": 95, "pain_score": 8}
        }
        res = self.client.post('/api/clinical/encounters/create/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        encounter_id = res.data["encounter_id"]

        # Verify in DB
        enc = ClinicalEncounter.objects.get(pk=encounter_id)
        self.assertEqual(enc.encounter_status, EncounterStatus.IN_PROGRESS)
        self.assertEqual(enc.vitals_summary["pain_score"], 8)

        # Complete encounter
        complete_payload = {
            "treatment_administered": "Administered 5mg oral morphine titration. Nebulization given.",
            "follow_up_recommendation": "Nurse visit scheduled in 48 hours for pain re-assessment."
        }
        comp_res = self.client.post(f'/api/clinical/encounters/{encounter_id}/complete/', complete_payload, format='json')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)

        enc.refresh_from_db()
        self.assertEqual(enc.encounter_status, EncounterStatus.COMPLETED)
        self.assertIsNotNone(enc.end_time)

    def test_encounter_cross_tenant_denial(self):
        # Doctor B (Org B) attempts to initiate encounter for Patient in Org A
        self.client.force_authenticate(user=self.doctor_b)
        payload = {
            "patient_id": self.patient_a.id,
            "encounter_type": EncounterType.HOME_VISIT,
            "chief_complaint": "Cross-tenant intrusion attempt"
        }
        res = self.client.post('/api/clinical/encounters/create/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Cross-tenant access violation", res.data["error"])

    def test_problem_list_doctor_authority(self):
        # Doctor successfully diagnoses
        self.client.force_authenticate(user=self.doctor_a)
        payload = {
            "patient_id": self.patient_a.id,
            "condition_name": "Malignant Neoplasm of Bronchus and Lung",
            "icd10_code": "C34.9",
            "severity": ProblemSeverity.SEVERE,
            "clinical_status": ClinicalStatus.ACTIVE,
            "notes": "Histopathologically confirmed Stage IV NSCLC."
        }
        res = self.client.post('/api/clinical/problems/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ProblemList.objects.filter(patient=self.patient_a, icd10_code="C34.9").count(), 1)

    def test_problem_list_non_doctor_denial(self):
        # Nurse attempting to add formal diagnosis
        self.client.force_authenticate(user=self.nurse_a)
        payload = {
            "patient_id": self.patient_a.id,
            "condition_name": "Unverified Clinical Diagnosis",
            "icd10_code": "R69"
        }
        res = self.client.post('/api/clinical/problems/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Clinical authority violation", res.data["error"])

    def test_medication_administration_mar(self):
        # Nurse administers medication
        self.client.force_authenticate(user=self.nurse_a)
        payload = {
            "patient_id": self.patient_a.id,
            "medication_name": "Morphine Oral Solution 10mg/5ml",
            "dose_administered": "5mg",
            "route": MedicationRoute.ORAL,
            "adverse_reaction_noted": "None. Pain reduced to score 3 after 30 mins."
        }
        res = self.client.post('/api/clinical/medications/administer/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(MedicationAdministrationRecord.objects.filter(patient=self.patient_a).count(), 1)

        # Volunteer denied MAR
        self.client.force_authenticate(user=self.volunteer_a)
        res_vol = self.client.post('/api/clinical/medications/administer/', payload, format='json')
        self.assertEqual(res_vol.status_code, status.HTTP_403_FORBIDDEN)

    def test_clinical_referral_doctor_authority(self):
        # Doctor creates referral from Org A to Org B
        self.client.force_authenticate(user=self.doctor_a)
        payload = {
            "patient_id": self.patient_a.id,
            "to_organization_id": self.org_b.id,
            "specialty": "Palliative Pain and Symptom Control",
            "urgency": ReferralUrgency.URGENT,
            "clinical_summary": "Intractable neuropathic pain requiring specialized neurolytic block assessment."
        }
        res = self.client.post('/api/clinical/referrals/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        referral_id = res.data["referral_id"]
        ref = ClinicalReferral.objects.get(pk=referral_id)
        self.assertEqual(ref.referral_status, ReferralStatus.PENDING)
        self.assertEqual(ref.urgency, ReferralUrgency.URGENT)

        # Non-doctor denied referral
        self.client.force_authenticate(user=self.nurse_a)
        res_nurse = self.client.post('/api/clinical/referrals/', payload, format='json')
        self.assertEqual(res_nurse.status_code, status.HTTP_403_FORBIDDEN)
