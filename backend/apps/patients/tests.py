from django.test import TestCase
from rest_framework.test import APIClient
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import Patient, CarePlan, VitalsReading, PatientLifecycleStatus

class ClinicalWorkflowTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org = Organization.objects.create(name="Kozhikode Care", district="Kozhikode", registration_number="KZD-101")
        self.nurse = User.objects.create_user(username="nurse_anitha", password="pass1234", role=UserRole.NURSE, organization=self.org)
        self.doctor = User.objects.create_user(username="dr_suresh", password="pass1234", role=UserRole.DOCTOR, organization=self.org)

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="PAT-501",
            name="Karthyayani Amma",
            age=74,
            gender="Female",
            blood_group="O+",
            district="Kozhikode",
            ward="Ward 14",
            address="Chevayur",
            phone="9847012345",
            lifecycle_status=PatientLifecycleStatus.REGISTRATION,
            diagnosis="Osteoarthritis & Pain Management"
        )

    def test_patient_lifecycle_transitions(self):
        """Test transitioning patient through clinical lifecycle stages."""
        self.client.force_authenticate(user=self.nurse)
        
        # Transition to Active Care
        response = self.client.patch(f'/api/patients/{self.patient.id}/', {'lifecycle_status': PatientLifecycleStatus.ACTIVE_CARE})
        self.assertEqual(response.status_code, 200)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.lifecycle_status, PatientLifecycleStatus.ACTIVE_CARE)

    def test_care_plan_creation(self):
        """Test attaching a structured care plan to a patient."""
        care_plan = CarePlan.objects.create(
            patient=self.patient,
            primary_nurse_name="Nurse Anitha",
            assigned_doctor_name="Dr. Suresh Kumar",
            care_goals="Pain reduction to <= 3/10, bi-weekly dressing",
            review_frequency_days=14
        )
        self.assertEqual(self.patient.care_plan, care_plan)
        self.assertEqual(self.patient.care_plan.primary_nurse_name, "Nurse Anitha")

    def test_immutable_vitals_history(self):
        """Test recording vitals creates an immutable historical log."""
        self.client.force_authenticate(user=self.nurse)

        # Record 1st vitals
        v1 = VitalsReading.objects.create(patient=self.patient, bp="130/80", pulse=76, spo2=97, temperature=98.4, pain_scale=4, recorded_by="Nurse Anitha")
        # Record 2nd vitals
        v2 = VitalsReading.objects.create(patient=self.patient, bp="125/82", pulse=72, spo2=98, temperature=98.6, pain_scale=2, recorded_by="Nurse Anitha")

        self.assertEqual(self.patient.vitals_history.count(), 2)
        vitals_list = list(self.patient.vitals_history.all())
        self.assertEqual(vitals_list[0].bp, "130/80")
        self.assertEqual(vitals_list[1].bp, "125/82")

    def test_vitals_out_of_bounds_validation(self):
        """Out-of-bounds vitals payload (e.g. SpO2 = 250) returns HTTP 400 Bad Request."""
        self.client.force_authenticate(user=self.nurse)

        response = self.client.post(f'/api/patients/{self.patient.id}/add_vitals/', {
            'bp': '130/80',
            'pulse': 76,
            'spo2': 250, # Invalid SpO2 (> 100)
            'pain_scale': 4
        })
        self.assertEqual(response.status_code, 400)


class Phase15SecurityAndInteroperabilityTests(TestCase):

    def setUp(self):
        from apps.patients.models import (
            PatientConsent, PatientDataScope, ConsentPurpose, ConsentStatus, PatientAuditLog
        )
        self.org = Organization.objects.create(
            name="Kozhikode Palliative Society",
            district="Kozhikode",
            registration_number="REG-TEST-P15-001",
            phone="9847000100"
        )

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
        from apps.patients.consent_engine import ConsentAccessEvaluator
        from apps.patients.models import PatientDataScope, ConsentPurpose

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
        from apps.patients.consent_engine import ConsentAccessEvaluator
        from apps.patients.models import PatientDataScope, ConsentPurpose, PatientAuditLog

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
        from apps.patients.fhir_adapters import FHIRPatientAdapter, FHIRObservationAdapter, FHIRBundleBuilder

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
        from apps.visits.sync_engine import OfflineSyncEngine
        from django.utils import timezone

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
        from apps.ai_services.cds_engine import ClinicalDecisionSupportEngine, CDSReviewStatus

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
        from apps.alerts.models import ClinicalAlert, AlertSeverity
        from apps.alerts.notification_orchestrator import NotificationOrchestrator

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


class SecurityAndTenantIsolationTests(TestCase):

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()

        # Organization 1 (Kozhikode Center)
        self.org_a = Organization.objects.create(
            name="Kozhikode Palliative Care Unit",
            district="Kozhikode",
            registration_number="REG-TEST-ORGA-001",
            phone="9847000200"
        )
        self.doc_a = User.objects.create_user(username="dr_anand_a", role=UserRole.DOCTOR, organization=self.org_a, phone="9847000001")
        self.nurse_a = User.objects.create_user(username="nurse_mini_a", role=UserRole.NURSE, organization=self.org_a, phone="9847000002")
        self.vol_a = User.objects.create_user(username="vol_rahul_a", role=UserRole.VOLUNTEER, organization=self.org_a, phone="9847000003")
        self.driver_a = User.objects.create_user(username="driver_shyam_a", role=UserRole.AMBULANCE_DRIVER, organization=self.org_a, phone="9847000004")
        self.admin_a = User.objects.create_user(username="admin_suresh_a", role=UserRole.ORG_ADMIN, organization=self.org_a, phone="9847000005")

        # Organization 2 (Ernakulam Center)
        self.org_b = Organization.objects.create(
            name="Ernakulam General Palliative Hospice",
            district="Ernakulam",
            registration_number="REG-TEST-ORGB-002",
            phone="9847000300"
        )

        self.doc_b = User.objects.create_user(username="dr_rohit_b", role=UserRole.DOCTOR, organization=self.org_b, phone="9847000006")
        self.nurse_b = User.objects.create_user(username="nurse_meera_b", role=UserRole.NURSE, organization=self.org_b, phone="9847000007")

        # Patient in Org A
        self.patient_a = Patient.objects.create(
            organization=self.org_a,
            patient_id_code="CK-PAT-KZD-001",
            name="Madhavan Pillai",
            age=68,
            gender="Male",
            district="Kozhikode",
            ward="Ward 12",
            address="Kozhikode Beach Road",
            phone="9847011111",
            diagnosis="Malignant Mesothelioma (Stage IV)",
            risk_level="High Risk",
            emergency_contact_name="Ramesh Pillai",
            emergency_contact_phone="9847022222"
        )

    def test_01_cross_tenant_idor_protection_on_patient_retrieval(self):
        """User from Org B must NOT be able to view or access Patient belonging to Org A."""
        self.client.force_authenticate(user=self.doc_b)
        response = self.client.get(f'/api/patients/{self.patient_a.id}/')
        self.assertEqual(response.status_code, 404)

    def test_02_cross_tenant_mutation_blocked(self):
        """Nurse from Org B cannot add vitals to a patient in Org A."""
        self.client.force_authenticate(user=self.nurse_b)
        response = self.client.post(f'/api/patients/{self.patient_a.id}/add_vitals/', {
            'bp': '120/80',
            'pulse': 72,
            'spo2': 98,
            'pain_scale': 2
        })
        self.assertEqual(response.status_code, 404)

    def test_03_volunteer_role_clinical_field_redaction(self):
        """Volunteer querying a patient within their org receives demographics but clinical data is redacted."""
        self.client.force_authenticate(user=self.vol_a)
        response = self.client.get(f'/api/patients/{self.patient_a.id}/?purpose=VOLUNTEER_LOGISTICS')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['name'], "Madhavan Pillai")
        self.assertEqual(data['diagnosis'], "[REDACTED - SENSITIVE CLINICAL DATA]")
        self.assertEqual(data['vitals_history'], [])

    def test_04_break_glass_emergency_justification_and_post_event_review(self):
        """Ambulance driver invokes break-glass access; Admin performs post-event audit sign-off."""
        from apps.patients.consent_engine import ConsentAccessEvaluator
        from apps.patients.models import (
            PatientDataScope, ConsentPurpose, BreakGlassEventReview, BreakGlassReviewStatus
        )
        from django.utils import timezone

        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=self.driver_a,
            patient=self.patient_a,
            purpose=ConsentPurpose.EMERGENCY_CARE
        )
        self.assertTrue(allowed)
        self.assertIn(PatientDataScope.CLINICAL_VITALS, scopes)

        event_review = BreakGlassEventReview.objects.create(
            patient=self.patient_a,
            user=self.driver_a,
            user_role=UserRole.AMBULANCE_DRIVER,
            justification_reason="Emergency roadside resuscitation and acute hypoxia stabilization.",
            accessed_scopes=scopes,
            duration_minutes=45,
            review_status=BreakGlassReviewStatus.PENDING_AUDIT_REVIEW
        )
        self.assertEqual(event_review.review_status, BreakGlassReviewStatus.PENDING_AUDIT_REVIEW)

        event_review.review_status = BreakGlassReviewStatus.APPROVED_JUSTIFIED
        event_review.reviewed_by_admin = self.admin_a
        event_review.admin_review_notes = "Verified clinical emergency call timestamp and on-scene ambulance dispatch."
        event_review.reviewed_at = timezone.now()
        event_review.save()

        self.assertEqual(event_review.review_status, BreakGlassReviewStatus.APPROVED_JUSTIFIED)
        self.assertEqual(event_review.reviewed_by_admin.username, "admin_suresh_a")


class FHIRResourceValidationTests(TestCase):

    def setUp(self):
        from apps.patients.models import MedicationPlan
        self.org = Organization.objects.create(
            name="Kottayam Palliative Care Hospice",
            district="Kottayam",
            registration_number="REG-TEST-KTM-001",
            phone="9847000400"
        )


        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-KTM-001",
            name="Achuthan Namboothiri",
            age=76,
            gender="Male",
            district="Kottayam",
            ward="Pala Ward 4",
            address="Illam, Pala Road",
            phone="9847077777",
            diagnosis="Carcinoma of Colon with Peritoneal Spread",
            risk_level="High Risk"
        )

        self.vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="138/86",
            pulse=84,
            spo2=96,
            temperature=98.6,
            pain_scale=5,
            respiratory_rate=18,
            recorded_by="nurse_renuka"
        )

        self.med_plan = MedicationPlan.objects.create(
            patient=self.patient,
            medicine_name="Tramadol Hydrochloride",
            dosage="50mg",
            route="Oral",
            frequency="Twice daily after meals",
            prescribed_by_doctor="Dr. Thomas Chacko"
        )

    def test_01_fhir_patient_resource_schema(self):
        """FHIR Patient resource must contain valid FHIR R4 structure and identifier systems."""
        from apps.patients.fhir_adapters import FHIRPatientAdapter

        fhir_patient = FHIRPatientAdapter.to_fhir(self.patient)

        self.assertEqual(fhir_patient["resourceType"], "Patient")
        self.assertEqual(fhir_patient["id"], f"carelink-pat-{self.patient.id}")
        self.assertTrue(fhir_patient["active"])
        self.assertEqual(fhir_patient["gender"], "male")
        self.assertEqual(fhir_patient["name"][0]["text"], "Achuthan Namboothiri")
        self.assertEqual(fhir_patient["name"][0]["use"], "official")
        self.assertEqual(fhir_patient["telecom"][0]["system"], "phone")
        self.assertEqual(fhir_patient["telecom"][0]["value"], "9847077777")

    def test_02_fhir_observation_loinc_coding_standards(self):
        """FHIR Observation must use official LOINC system http://loinc.org and UCUM units."""
        from apps.patients.fhir_adapters import FHIRObservationAdapter

        observations = FHIRObservationAdapter.to_fhir_observations(self.vitals)
        self.assertTrue(len(observations) >= 4)

        loinc_map = {
            "2708-6": "%",            # Oxygen saturation SpO2
            "8867-4": "beats/minute", # Heart rate
            "72514-3": "score",       # Pain severity
            "85354-9": "mm[Hg]"       # Blood pressure panel
        }


        found_codes = set()
        for obs in observations:
            self.assertEqual(obs["resourceType"], "Observation")
            self.assertEqual(obs["status"], "final")
            self.assertEqual(obs["category"][0]["coding"][0]["code"], "vital-signs")

            code = obs["code"]["coding"][0]["code"]
            system = obs["code"]["coding"][0]["system"]
            self.assertEqual(system, "http://loinc.org")
            found_codes.add(code)

            if code in ["2708-6", "8867-4", "72514-3"]:
                expected_unit = loinc_map[code]
                self.assertEqual(obs["valueQuantity"]["unit"], expected_unit)

        self.assertIn("2708-6", found_codes)
        self.assertIn("8867-4", found_codes)
        self.assertIn("72514-3", found_codes)
        self.assertIn("85354-9", found_codes)

    def test_03_fhir_medication_statement_schema(self):
        """FHIR MedicationStatement must contain active status, medication name, and dosage."""
        from apps.patients.fhir_adapters import FHIRMedicationStatementAdapter

        med_statement = FHIRMedicationStatementAdapter.to_fhir(self.med_plan)

        self.assertEqual(med_statement["resourceType"], "MedicationStatement")
        self.assertEqual(med_statement["status"], "active")
        self.assertEqual(med_statement["medicationCodeableConcept"]["text"], "Tramadol Hydrochloride 50mg")
        self.assertIn("Twice daily", med_statement["dosage"][0]["text"])

    def test_04_fhir_bundle_collection_integrity(self):
        """FHIR Bundle builder aggregates all resources into a valid collection bundle."""
        from apps.patients.fhir_adapters import FHIRBundleBuilder

        bundle = FHIRBundleBuilder.build_patient_record_bundle(self.patient)

        self.assertEqual(bundle["resourceType"], "Bundle")
        self.assertEqual(bundle["type"], "collection")
        self.assertGreaterEqual(bundle["total"], 5)

        full_urls = [entry["fullUrl"] for entry in bundle["entry"]]
        self.assertTrue(any(f"Patient/carelink-pat-{self.patient.id}" in url for url in full_urls))
        self.assertTrue(any(f"Observation/obs-spo2-{self.vitals.id}" in url for url in full_urls))


class ProductionSecurityGateTests(TestCase):

    def setUp(self):
        from rest_framework.test import APIClient
        from apps.patients.models import CategoryTier, RiskLevel
        self.client = APIClient()


        # Organization 1 (Kozhikode)
        self.org_1 = Organization.objects.create(
            name="Kozhikode Palliative Society Gate",
            district="Kozhikode",
            registration_number="REG-GATE-001",
            phone="9847000901"
        )
        self.doc_1 = User.objects.create_user(username="dr_gate_1", role=UserRole.DOCTOR, organization=self.org_1)
        self.nurse_1 = User.objects.create_user(username="nurse_gate_1", role=UserRole.NURSE, organization=self.org_1)

        # Organization 2 (Ernakulam)
        self.org_2 = Organization.objects.create(
            name="Ernakulam General Hospice Gate",
            district="Ernakulam",
            registration_number="REG-GATE-002",
            phone="9847000902"
        )
        self.doc_2 = User.objects.create_user(username="dr_gate_2", role=UserRole.DOCTOR, organization=self.org_2)

        # Patient in Org 1
        self.patient_1 = Patient.objects.create(
            organization=self.org_1,
            patient_id_code="CK-PAT-GATE-001",
            name="Vasudevan Namboothiri",
            age=74,
            gender="Male",
            district="Kozhikode",
            ward="Ward 10",
            address="Temple Road, Kozhikode",
            phone="9847012399",
            category_tier=CategoryTier.CAT_A,
            diagnosis="Carcinoma of Pancreas",
            risk_level=RiskLevel.HIGH
        )

        self.care_plan_1 = CarePlan.objects.create(
            patient=self.patient_1,
            primary_nurse_name="nurse_gate_1",
            assigned_doctor_name="dr_gate_1",
            care_goals="Pain management, bi-weekly palliative home visits.",
            review_frequency_days=14
        )

    def test_01_audit_chain_tamper_detection(self):
        """Altering a historical audit record breaks the SHA-256 integrity chain and is flagged immediately."""
        from apps.patients.models import PatientAuditLog
        log1 = PatientAuditLog.objects.create(patient=self.patient_1, user_username="nurse_gate_1", user_role="NURSE", action="VIEW", details="Viewed basic info")
        log2 = PatientAuditLog.objects.create(patient=self.patient_1, user_username="dr_gate_1", user_role="DOCTOR", action="PRESCRIBE", details="Prescribed oral morphine")
        log3 = PatientAuditLog.objects.create(patient=self.patient_1, user_username="nurse_gate_1", user_role="NURSE", action="ADD_VITALS", details="Recorded SpO2 96%")

        is_valid, total_checked, errors = PatientAuditLog.verify_integrity_chain(self.patient_1)
        self.assertTrue(is_valid)
        self.assertEqual(total_checked, 3)
        self.assertEqual(len(errors), 0)

        PatientAuditLog.objects.filter(id=log2.id).update(details="Maliciously altered prescription record")

        is_valid_tampered, _, errors_tampered = PatientAuditLog.verify_integrity_chain(self.patient_1)
        self.assertFalse(is_valid_tampered)
        self.assertTrue(any("Tampered entry" in err for err in errors_tampered))

    def test_02_offline_mutation_replay_and_clock_skew_protection(self):
        """Mutations older than 30 days or future skewed > 2 hours are rejected by the sync engine."""
        from apps.visits.sync_engine import OfflineSyncEngine
        from apps.visits.models import SyncOperationStatus, SyncResolutionStrategy
        from django.utils import timezone
        from datetime import timedelta
        stale_time = timezone.now() - timedelta(days=45)
        future_time = timezone.now() + timedelta(hours=6)


        stale_batch = [
            {
                "operation_id": "op_stale_mutation_replay_01",
                "entity_type": "VITALS",
                "operation_type": "ADD_VITALS",
                "client_timestamp": stale_time.isoformat(),
                "payload": {"patient_id": self.patient_1.id, "bp": "120/80", "pulse": 72, "spo2": 98, "pain_scale": 1}
            },
            {
                "operation_id": "op_future_mutation_skew_02",
                "entity_type": "VITALS",
                "operation_type": "ADD_VITALS",
                "client_timestamp": future_time.isoformat(),
                "payload": {"patient_id": self.patient_1.id, "bp": "130/85", "pulse": 76, "spo2": 97, "pain_scale": 2}
            }
        ]

        res = OfflineSyncEngine.process_mutation_batch(self.nurse_1, "tablet_gate_01", stale_batch)
        self.assertEqual(res["applied"], 0)
        self.assertEqual(res["results"][0]["status"], SyncOperationStatus.REJECTED)
        self.assertEqual(res["results"][0]["strategy"], SyncResolutionStrategy.REJECT_STALE)
        self.assertEqual(res["results"][1]["status"], SyncOperationStatus.REJECTED)

    def test_03_nested_object_level_bola_idor_prevention(self):
        """Doctor from Org 2 cannot read or modify CarePlan belonging to Patient in Org 1."""
        self.client.force_authenticate(user=self.doc_2)

        res_get = self.client.get(f'/api/patients/{self.patient_1.id}/')
        self.assertEqual(res_get.status_code, 404)

        res_post = self.client.post(f'/api/patients/{self.patient_1.id}/add_vitals/', {
            'bp': '120/80',
            'pulse': 70,
            'spo2': 99,
            'pain_scale': 0
        })
        self.assertEqual(res_post.status_code, 404)

    def test_04_sql_injection_resilience(self):
        """Raw SQL injection query payloads in search parameters are safely parametrized."""
        self.client.force_authenticate(user=self.doc_1)

        malicious_queries = [
            "' OR '1'='1",
            "'; DROP TABLE patients_patient; --",
            "admin'--",
            "1 UNION SELECT 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20--"
        ]

        for query in malicious_queries:
            res = self.client.get(f'/api/patients/?search={query}')
            self.assertEqual(res.status_code, 200)
            self.assertTrue(Patient.objects.filter(id=self.patient_1.id).exists())

    def test_05_file_upload_mime_and_extension_security(self):
        """Clinical attachment validator rejects dangerous executable extensions and non-clinical MIME types."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.exceptions import ValidationError
        from apps.patients.validators import validate_clinical_attachment

        bad_file = SimpleUploadedFile("malicious_script.exe", b"MZ\x90\x00executable content", content_type="application/octet-stream")
        with self.assertRaises(ValidationError):
            validate_clinical_attachment(bad_file)

        php_file = SimpleUploadedFile("exploit.php", b"<?php system($_GET['cmd']); ?>", content_type="application/x-php")
        with self.assertRaises(ValidationError):
            validate_clinical_attachment(php_file)

        pdf_file = SimpleUploadedFile("clinical_discharge_summary.pdf", b"%PDF-1.4 valid content", content_type="application/pdf")
        self.assertTrue(validate_clinical_attachment(pdf_file))

        jpg_file = SimpleUploadedFile("wound_photo.jpg", b"\xFF\xD8\xFF\xE0 valid jpg", content_type="image/jpeg")
        self.assertTrue(validate_clinical_attachment(jpg_file))





