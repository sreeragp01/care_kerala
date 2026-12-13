import json
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, VitalsReading, ProblemList, ProblemSeverity, ClinicalStatus,
    ClinicalEncounter, EncounterType, EncounterStatus,
    CareTask, CareTaskPriority, CareTaskStatus
)
from apps.ai_services.models import ClinicalDecisionSupportLog, CDSReviewStatus

class Phase20ClinicalDecisionSupportTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.org = Organization.objects.create(
            name="Calicut Government Medical College Palliative Dept",
            registration_number="REG-CLT-GMC-01",
            phone="0495-2350212",
            status=OrganizationStatus.ACTIVE,
            district="Kozhikode"
        )

        self.doctor = User.objects.create_user(
            username="dr_sharma",
            password="SecurePassword123!",
            role=UserRole.DOCTOR,
            organization=self.org,
            email="dr.sharma@carelink.kerala.gov.in"
        )

        self.patient = Patient.objects.create(
            name="Devaki Amma",
            age=75,
            gender="F",
            organization=self.org,
            district="Kozhikode",
            phone="9847333001",
            address="Medical College Road, Calicut"
        )

    def test_news2_deterioration_scoring(self):
        self.client.force_authenticate(user=self.doctor)

        # Record vitals with low SpO2 and high pain score
        VitalsReading.objects.create(
            patient=self.patient,
            recorded_by=self.doctor,
            bp="85/55", # Hypotension
            pulse=125,  # Tachycardia
            spo2=86,    # Critical Hypoxia
            pain_scale=9
        )

        res = self.client.post(
            f'/api/ai/cds/evaluate/{self.patient.id}/',
            {"symptoms": "Severe acute breathlessness and intense chest pain"},
            format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["risk_tier"], "HIGH")
        self.assertGreaterEqual(res.data["risk_score"], 70)
        self.assertIn("CRITICAL_HYPOXIA", str(res.data["rules_triggered"]))
        self.assertIn("WHO", res.data["protocol_reference"])

    def test_prescription_contraindication_safety_check(self):
        self.client.force_authenticate(user=self.doctor)

        # Patient with hypoxia
        VitalsReading.objects.create(
            patient=self.patient,
            recorded_by=self.doctor,
            bp="110/70",
            pulse=82,
            spo2=85,
            pain_scale=8
        )

        candidate_meds = [
            {"medicine_name": "Morphine Oral Solution 10mg", "dosage": "10mg", "frequency": "Q4H"}
        ]
        res = self.client.post(
            f'/api/ai/cds/prescription-safety/{self.patient.id}/',
            {"medications": candidate_meds},
            format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["requires_override_justification"])
        self.assertEqual(res.data["safety_verdict"], "FLAGGED_FOR_REVIEW")
        self.assertEqual(res.data["safety_alerts"][0]["code"], "OPIOID_RESPIRATORY_DEPRESSION_RISK")

    def test_missed_visit_care_gap_prediction(self):
        self.client.force_authenticate(user=self.doctor)

        # Create overdue CareTasks
        past_due = timezone.now() - timezone.timedelta(days=4)
        for i in range(3):
            CareTask.objects.create(
                patient=self.patient,
                organization=self.org,
                title=f"Wound Dressing Care Task #{i+1}",
                status=CareTaskStatus.PENDING,
                due_date=past_due
            )

        res = self.client.get(f'/api/ai/cds/missed-visit-risk/{self.patient.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["missed_visit_risk_tier"], "HIGH")
        self.assertGreaterEqual(res.data["overdue_tasks_count"], 3)

    def test_longitudinal_clinical_summary(self):
        self.client.force_authenticate(user=self.doctor)

        # Add Diagnosis & Encounter
        ProblemList.objects.create(
            patient=self.patient,
            organization=self.org,
            diagnosed_by_doctor=self.doctor,
            condition_name="Ovarian Carcinoma with Peritoneal Carcinomatosis",
            icd10_code="C56",
            severity=ProblemSeverity.SEVERE,
            clinical_status=ClinicalStatus.ACTIVE
        )
        ClinicalEncounter.objects.create(
            patient=self.patient,
            organization=self.org,
            clinician=self.doctor,
            encounter_type=EncounterType.HOME_VISIT,
            encounter_status=EncounterStatus.COMPLETED,
            chief_complaint="Ascites distension and abdominal discomfort"
        )

        res = self.client.get(f'/api/ai/cds/longitudinal-summary/{self.patient.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("Ovarian Carcinoma", res.data["synthesized_clinical_brief"])
        self.assertEqual(res.data["total_encounters"], 1)

    def test_clinician_mandatory_override_justification(self):
        self.client.force_authenticate(user=self.doctor)

        # Create CDS Log entry
        log = ClinicalDecisionSupportLog.objects.create(
            patient=self.patient,
            risk_score=85,
            ai_interpretation="High risk acute deterioration alert."
        )

        # 1. Override without reason -> Rejected HTTP 400
        res_fail = self.client.post(
            f'/api/ai/cds/review/{log.id}/',
            {"status": "OVERRIDDEN"},
            format='json'
        )
        self.assertEqual(res_fail.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Override with clinical justification -> Accepted HTTP 200
        res_ok = self.client.post(
            f'/api/ai/cds/review/{log.id}/',
            {
                "status": "OVERRIDDEN",
                "action_taken": "Administered low-dose morphine with close respiratory monitor under direct physician supervision.",
                "override_reason": "Severe refractory cancer pain. Bedside oxygen concentrator active."
            },
            format='json'
        )
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        log.refresh_from_db()
        self.assertEqual(log.review_status, CDSReviewStatus.OVERRIDDEN)
        self.assertEqual(log.reviewing_clinician, self.doctor)
