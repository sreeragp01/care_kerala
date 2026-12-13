"""
CareLink Kerala — Phase 15 Automated Test Suite:
1. Purpose-Based Consent & ABAC Security Evaluation
2. FHIR R4 / ABDM Interoperability & LOINC Validation
3. Offline Sync 2.0 Idempotency & Conflict Resolution
4. Clinical Decision Support (CDS) Safety Engine & NEWS2 Rules
5. Multi-Channel Notification Orchestration
"""
from django.test import TestCase
from django.utils import timezone
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import (
    Patient, VitalsReading, MedicationPlan, CarePlan,
    PatientConsent, PatientDataScope, ConsentPurpose, ConsentStatus, PatientAuditLog
)
from apps.patients.consent_engine import ConsentAccessEvaluator
from apps.patients.fhir_adapters import FHIRPatientAdapter, FHIRObservationAdapter, FHIRBundleBuilder
from apps.visits.models import HomeVisit, VisitStatus, SyncMutationLog, SyncOperationStatus
from apps.visits.sync_engine import OfflineSyncEngine
from apps.ai_services.cds_engine import ClinicalDecisionSupportEngine, CDSReviewStatus
from apps.alerts.models import ClinicalAlert, AlertSeverity, AlertStatus
from apps.alerts.notification_orchestrator import NotificationOrchestrator


class Phase15SecurityAndInteroperabilityTests(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(name="Kozhikode Palliative Society", district="Kozhikode")
        self.doctor = User.objects.create_user(username="dr_anand", role=UserRole.DOCTOR, organization=self.org, phone="9847000001")
        self.nurse = User.objects.create_user(username="nurse_mini", role=UserRole.NURSE, organization=self.org, phone="9847000002")
        self.volunteer = User.objects.create_user(username="vol_rahul", role=UserRole.VOLUNTEER, organization=self.org, phone="9847000003")
        self.driver = User.objects.create_user(username="driver_shyam", role=UserRole.AMBULANCE_DRIVER, organization=self.org, phone="9847000004")

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-2026-001",
            name="Madhavan Nair",
            age=72,
            gender="Male",
            blood_group="O+",
            district="Kozhikode",
            ward="Ward 14 (Feroke)",
            address="House #12, Feroke Road",
            phone="9847012345",
            diagnosis="Advanced Pancreatic Adenocarcinoma (Stage IV)",
            risk_level="High Risk",
            emergency_contact_name="Suresh Nair",
            emergency_contact_phone="9847054321"
        )

        self.vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="170/105",
            pulse=88,
            spo2=87,  # Severe Hypoxia
            temperature=99.1,
            pain_scale=8,  # Severe Pain
            respiratory_rate=22,
            recorded_by="nurse_mini"
        )

    def test_01_consent_abac_volunteer_sanitization(self):
        """Volunteers should only see logistics/contact and have clinical history redacted."""
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=self.volunteer,
            patient=self.patient,
            purpose=ConsentPurpose.VOLUNTEER_LOGISTICS
        )
        self.assertTrue(allowed)
        self.assertIn(PatientDataScope.DEMOGRAPHICS, scopes)
        self.assertNotIn(PatientDataScope.CLINICAL_VITALS, scopes)

        raw_data = {
            "name": self.patient.name,
            "address": self.patient.address,
            "diagnosis": self.patient.diagnosis,
            "vitals_history": [{"bp": "170/105", "spo2": 87}]
        }
        sanitized = ConsentAccessEvaluator.sanitize_payload(raw_data, scopes)
        self.assertEqual(sanitized['diagnosis'], '[REDACTED - SENSITIVE CLINICAL DATA]')
        self.assertEqual(sanitized['vitals_history'], [])

    def test_02_consent_emergency_break_glass(self):
        """Emergency SOS / Ambulance driver triggers break-glass access with audit trail."""
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=self.driver,
            patient=self.patient,
            purpose=ConsentPurpose.EMERGENCY_CARE
        )
        self.assertTrue(allowed)
        self.assertIn(PatientDataScope.CLINICAL_VITALS, scopes)
        
        # Verify break-glass audit log entry
        audit = PatientAuditLog.objects.filter(patient=self.patient, action='EMERGENCY_BREAK_GLASS_ACCESS').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.user_username, "driver_shyam")
        self.assertTrue(len(audit.integrity_hash) == 64)  # SHA-256 hash verified

    def test_03_fhir_r4_patient_and_observation_adapters(self):
        """FHIR Adapters must produce valid HL7 FHIR R4 schemas with correct LOINC codes."""
        fhir_patient = FHIRPatientAdapter.to_fhir(self.patient)
        self.assertEqual(fhir_patient["resourceType"], "Patient")
        self.assertEqual(fhir_patient["name"][0]["text"], "Madhavan Nair")
        self.assertEqual(fhir_patient["gender"], "male")

        fhir_observations = FHIRObservationAdapter.to_fhir_observations(self.vitals)
        self.assertTrue(len(fhir_observations) >= 3)
        
        # Verify LOINC code 2708-6 for SpO2
        spo2_obs = next(obs for obs in fhir_observations if obs["code"]["coding"][0]["code"] == "2708-6")
        self.assertEqual(spo2_obs["valueQuantity"]["value"], 87)
        self.assertEqual(spo2_obs["valueQuantity"]["unit"], "%")

        # Verify FHIR Bundle Builder
        bundle = FHIRBundleBuilder.build_patient_record_bundle(self.patient)
        self.assertEqual(bundle["resourceType"], "Bundle")
        self.assertEqual(bundle["type"], "collection")
        self.assertTrue(bundle["total"] >= 2)

    def test_04_offline_sync_2_idempotency_and_vitals_append(self):
        """Sync 2.0 must reject duplicate operation_id idempotently and append vitals safely."""
        op_id = "op_test_unique_uuid_9999"
        mutation_batch = [
            {
                "operation_id": op_id,
                "entity_type": "VITALS",
                "operation_type": "ADD_VITALS",
                "client_timestamp": timezone.now().isoformat(),
                "payload": {
                    "patient_id": self.patient.id,
                    "bp": "130/80",
                    "pulse": 76,
                    "spo2": 96,
                    "pain_scale": 2
                }
            }
        ]

        # 1st Execution: Should Apply
        res1 = OfflineSyncEngine.process_mutation_batch(self.nurse, "device_field_tab_01", mutation_batch)
        self.assertEqual(res1["applied"], 1)
        self.assertEqual(res1["duplicates"], 0)

        # 2nd Execution with same operation_id: Should be ignored idempotently
        res2 = OfflineSyncEngine.process_mutation_batch(self.nurse, "device_field_tab_01", mutation_batch)
        self.assertEqual(res2["applied"], 0)
        self.assertEqual(res2["duplicates"], 1)

    def test_05_clinical_decision_support_safety_rules(self):
        """CDS Safety Engine must evaluate severe vitals and trigger high-risk clinical recommendations."""
        cds_result = ClinicalDecisionSupportEngine.evaluate(
            patient=self.patient,
            symptoms="Severe breathlessness and sharp upper quadrant pain",
            vitals=self.vitals
        )
        self.assertGreaterEqual(cds_result["risk_score"], 70)
        self.assertEqual(cds_result["risk_tier"], "HIGH")
        self.assertIn("CRITICAL_HYPOXIA: SpO2 < 88% represents severe respiratory compromise.", cds_result["rules_triggered"])
        self.assertEqual(cds_result["review_status"], CDSReviewStatus.PENDING_REVIEW)

    def test_06_notification_orchestration_multi_channel(self):
        """Notification Orchestrator should log multi-channel dispatches for critical alerts."""
        alert = ClinicalAlert.objects.create(
            organization=self.org,
            patient=self.patient,
            alert_type='VITAL_ABNORMAL',
            severity=AlertSeverity.CRITICAL,
            title='Critical SpO2 Hypoxia Detected',
            message='Patient SpO2 is 87%. Immediate clinician intervention required.'
        )

        dispatch_res = NotificationOrchestrator.dispatch_alert(
            alert=alert,
            priority='CRITICAL',
            target_users=[self.doctor, self.nurse]
        )
        self.assertGreater(dispatch_res["dispatches_count"], 0)
        self.assertEqual(dispatch_res["priority"], 'CRITICAL')
