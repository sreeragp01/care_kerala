"""
CareLink Kerala — Phase 15.5 Clinical Decision Support (CDS) Governance & Boundaries Test Suite
Tests:
1. NEWS2 Extreme Boundary Scoring (Severe Hypoxia, Hypertensive Crisis, Bradycardia)
2. Normal Range Low Risk Validation
3. Missing Vitals Uncertainty Computation
4. Clinical Protocol Registry Governance & Versioning
5. Clinician Override & Audit Log Sign-off
"""
from django.test import TestCase
from django.utils import timezone
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import Patient, VitalsReading
from apps.ai_services.models import ClinicalDecisionSupportLog, CDSReviewStatus
from apps.ai_services.cds_engine import ClinicalDecisionSupportEngine
from apps.ai_services.cds_protocols import ClinicalProtocolRegistry


class CDSGovernanceAndBoundariesTests(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(
            name="Thrissur Palliative Network",
            district="Thrissur",
            registration_number="REG-TEST-TCR-001",
            phone="9847000500"
        )
        self.doctor = User.objects.create_user(username="dr_vasudevan", role=UserRole.DOCTOR, organization=self.org)

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-TCR-001",
            name="Sankaran Ezhuthachan",
            age=79,
            gender="Male",
            district="Thrissur",
            ward="Ollur Ward 6",
            address="Near Ollur Church",
            phone="9847066666",
            diagnosis="Carcinoma of Tongue with Cervical Lymphadenopathy",
            risk_level="High Risk"
        )

    def test_01_news2_extreme_boundary_scoring(self):
        """Extreme vital abnormalities (SpO2=75%, BP=220/125, Pulse=135, Pain=10) trigger High Risk & Critical Rules."""
        extreme_vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="220/125",  # Hypertensive Crisis
            pulse=135,     # Severe Tachycardia
            spo2=75,       # Critical Hypoxia
            temperature=103.5,
            pain_scale=10, # Excruciating Pain
            respiratory_rate=32,
            recorded_by="nurse_anita"
        )

        res = ClinicalDecisionSupportEngine.evaluate(
            patient=self.patient,
            symptoms="Acute respiratory distress, severe bleeding, unbearable facial pain",
            vitals=extreme_vitals
        )

        self.assertGreaterEqual(res["risk_score"], 80)
        self.assertEqual(res["risk_tier"], "HIGH")
        self.assertTrue(any("CRITICAL_HYPOXIA" in rule for rule in res["rules_triggered"]))
        self.assertTrue(any("HYPERTENSIVE_CRISIS" in rule for rule in res["rules_triggered"]))
        self.assertTrue(any("SEVERE_PAIN_CRISIS" in rule for rule in res["rules_triggered"]))


    def test_02_normal_vitals_low_risk(self):
        """Normal physiological vitals produce Low Risk score (< 20%)."""
        normal_vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="120/80",
            pulse=72,
            spo2=99,
            temperature=98.4,
            pain_scale=0,
            respiratory_rate=16,
            recorded_by="nurse_anita"
        )

        res = ClinicalDecisionSupportEngine.evaluate(
            patient=self.patient,
            symptoms="Patient feels comfortable, no acute complaints",
            vitals=normal_vitals
        )

        self.assertLessEqual(res["risk_score"], 20)
        self.assertEqual(res["risk_tier"], "LOW")

    def test_03_missing_vitals_uncertainty_score(self):
        """When vitals are absent, CDS engine reflects increased uncertainty score."""
        res_no_vitals = ClinicalDecisionSupportEngine.evaluate(
            patient=self.patient,
            symptoms="Mild restlessness reported over phone",
            vitals=None
        )

        self.assertGreater(float(res_no_vitals["uncertainty_score"]), 0.20)
        self.assertEqual(res_no_vitals["vitals_snapshot"], {})

    def test_04_protocol_registry_governance_versioning(self):
        """Protocol registry returns active versions and evidence sources for NEWS2 and WHO Ladder."""
        news2_meta = ClinicalProtocolRegistry.get_protocol("NEWS2")
        self.assertIsNotNone(news2_meta)
        self.assertEqual(news2_meta["version"], "2.1")
        self.assertIn("Royal College of Physicians", news2_meta["governing_body"])

        who_meta = ClinicalProtocolRegistry.get_protocol("WHO_ANALGESIC_LADDER")
        self.assertIsNotNone(who_meta)
        self.assertEqual(who_meta["version"], "3.0-2019")

        all_protocols = ClinicalProtocolRegistry.get_all_protocols()
        self.assertIn("NEWS2", all_protocols)
        self.assertIn("WHO_ANALGESIC_LADDER", all_protocols)
        self.assertIn("IAPC_PALLIATIVE_DYSPNEA", all_protocols)

    def test_05_clinician_override_audit_workflow(self):
        """Clinician reviews CDS suggestion and records structured clinical override."""
        vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="140/90",
            pulse=82,
            spo2=94,
            pain_scale=6,
            recorded_by="nurse_anita"
        )

        cds_res = ClinicalDecisionSupportEngine.evaluate(
            patient=self.patient,
            symptoms="Moderate jaw pain",
            vitals=vitals
        )

        log_id = cds_res["cds_log_id"]
        log = ClinicalDecisionSupportLog.objects.get(id=log_id)
        self.assertEqual(log.review_status, CDSReviewStatus.PENDING_REVIEW)

        # Clinician overrides protocol
        log.review_status = CDSReviewStatus.OVERRIDDEN
        log.reviewing_clinician = self.doctor
        log.clinician_action_taken = "Patient has known opioid tolerance; prescribed Fentanyl patch 25 mcg/hr instead of oral Morphine."
        log.reviewed_at = timezone.now()
        log.save()

        log.refresh_from_db()
        self.assertEqual(log.review_status, CDSReviewStatus.OVERRIDDEN)
        self.assertEqual(log.reviewing_clinician.username, "dr_vasudevan")
        self.assertIn("Fentanyl patch", log.clinician_action_taken)
