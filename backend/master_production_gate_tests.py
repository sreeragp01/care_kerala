"""
CareLink Kerala — Master 6-Layer Production Release Validation Gate
Validates the entire integrated ecosystem across Phases 17–24:
Layer 1: Identity & Device Security (Phase 18)
Layer 2: Clinical Authority & Core Backbone (Phase 19)
Layer 3: Emergency Network & Disaster Operations (Phase 21)
Layer 4: FHIR R4 & ABDM Interoperability (Phase 22)
Layer 5: AI / CDS Clinical Safety (Phase 20)
Layer 6: Offline-First Field Synchronization 2.0 (Phase 23)
Command Center: Unified Operations Hub (Phase 24)
"""
import uuid
from datetime import timedelta
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone

from apps.authentication.models import (
    User, UserRole, UserDevice, SecurityEventAudit, SecurityEventType
)
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, VitalsReading, ProblemList, ProblemSeverity, ClinicalStatus,
    ClinicalEncounter, EncounterType, EncounterStatus,
    MedicationAdministrationRecord, MedicationRoute,
    Prescription, CareTask, CareTaskStatus,
    PatientConsent, ConsentStatus, PatientDataScope, ConsentPurpose
)
from apps.network.emergency_models import (
    EmergencyIncident, IncidentPriority, IncidentType, IncidentStatus,
    AmbulanceLocation, AmbulanceStatus, IncidentDispatch
)
from apps.blood_donors.models import BloodDonor
from apps.ai_services.models import ClinicalDecisionSupportLog, CDSReviewStatus
from apps.visits.models import HomeVisit, VisitStatus, SyncOperationStatus, SyncResolutionStrategy


class MasterProductionReleaseGateTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Primary Multi-tenant Organization (Ernakulam)
        self.org_ernakulam = Organization.objects.create(
            name="Ernakulam State Palliative Center",
            registration_number="KL-EKM-PAL-001",
            phone="0484-2300100",
            status=OrganizationStatus.ACTIVE,
            district="Ernakulam"
        )

        # Secondary Multi-tenant Organization (Kozhikode)
        self.org_kozhikode = Organization.objects.create(
            name="Kozhikode Community Hospice",
            registration_number="KL-KKD-HOS-002",
            phone="0495-2300200",
            status=OrganizationStatus.ACTIVE,
            district="Kozhikode"
        )

        # Users Across Roles
        self.super_admin = User.objects.create_superuser(
            username="kerala_super_admin",
            password="MasterAdminPassword123!",
            role=UserRole.SUPER_ADMIN,
            email="superadmin@carelink.kerala.gov.in"
        )
        self.platform_admin = User.objects.create_user(
            username="director_health",
            password="HealthDirectorPass123!",
            role=UserRole.PLATFORM_ADMIN,
            email="director@health.kerala.gov.in"
        )
        self.doctor = User.objects.create_user(
            username="dr_varghese",
            password="DoctorSecurePass123!",
            role=UserRole.DOCTOR,
            organization=self.org_ernakulam,
            email="dr.varghese@carelink.kerala.gov.in"
        )
        self.nurse = User.objects.create_user(
            username="nurse_anitha",
            password="NurseSecurePass123!",
            role=UserRole.NURSE,
            organization=self.org_ernakulam,
            email="nurse.anitha@carelink.kerala.gov.in"
        )
        self.volunteer = User.objects.create_user(
            username="vol_akhil",
            password="VolunteerPass123!",
            role=UserRole.VOLUNTEER,
            organization=self.org_ernakulam,
            email="vol.akhil@carelink.kerala.gov.in"
        )
        self.doctor_foreign = User.objects.create_user(
            username="dr_foreign_tenant",
            password="DoctorSecurePass123!",
            role=UserRole.DOCTOR,
            organization=self.org_kozhikode,
            email="dr.foreign@carelink.kerala.gov.in"
        )

        # Patient in Ernakulam
        self.patient = Patient.objects.create(
            name="Kunjiraman Master",
            age=79,
            gender="M",
            organization=self.org_ernakulam,
            district="Ernakulam",
            phone="9847100200",
            address="Edappally, Ernakulam"
        )

        # Active Patient Consent
        PatientConsent.objects.create(
            patient=self.patient,
            granted_to_user=self.doctor,
            purpose=ConsentPurpose.DIRECT_TREATMENT,
            allowed_scopes=[PatientDataScope.FULL_CLINICAL, PatientDataScope.DEMOGRAPHICS],
            status=ConsentStatus.ACTIVE
        )

    # =========================================================================
    # LAYER 1: IDENTITY, DEVICE SECURITY & AUDIT GATE (Phase 18)
    # =========================================================================
    def test_layer1_device_trust_and_mfa_challenge(self):
        # 1. Login with new untrusted device -> triggers MFA Challenge
        login_res = self.client.post('/api/auth/device/login/', {
            "username": "dr_varghese",
            "password": "DoctorSecurePass123!",
            "device_id": "IPHONE-SEC-DOC-99",
            "device_model": "Dr. Varghese iPhone 15 Pro",
            "os_name": "iOS"
        }, format='json')
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertTrue(login_res.data.get("mfa_required"))
        
        # Verify Device created untrusted
        dev = UserDevice.objects.get(device_id="IPHONE-SEC-DOC-99")
        self.assertFalse(dev.is_trusted)

        # 2. Verify MFA OTP -> Promotes to Trusted & issues JWT Tokens
        verify_res = self.client.post('/api/auth/device/mfa-verify/', {
            "username": "dr_varghese",
            "device_id": "IPHONE-SEC-DOC-99",
            "otp": "123456"
        }, format='json')
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", verify_res.data)

        dev.refresh_from_db()
        self.assertTrue(dev.is_trusted)

        # 3. Verify Security Audit Log Recorded
        audits = SecurityEventAudit.objects.filter(user=self.doctor)
        self.assertTrue(audits.filter(event_type=SecurityEventType.MFA_VERIFIED).exists())

    # =========================================================================
    # LAYER 2: CLINICAL AUTHORITY & WORKFLOW ENGINE GATE (Phase 19)
    # =========================================================================
    def test_layer2_clinical_authority_and_encounters(self):
        # 1. Doctor initiates clinical encounter
        self.client.force_authenticate(user=self.doctor)
        enc_res = self.client.post('/api/clinical/encounters/create/', {
            "patient_id": self.patient.id,
            "encounter_type": EncounterType.HOME_VISIT,
            "chief_complaint": "Acute breakthrough neuropathic pain",
            "clinical_assessment_notes": "Patient in palliative Stage IV pancreatic neoplasm."
        }, format='json')
        self.assertEqual(enc_res.status_code, status.HTTP_201_CREATED)
        enc_id = enc_res.data["encounter_id"]

        # 2. Complete encounter
        comp_res = self.client.post(f'/api/clinical/encounters/{enc_id}/complete/', {
            "treatment_administered": "Titrated fentanyl transdermal patch 25mcg/hr."
        }, format='json')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)

        # 3. Doctor adds formal ICD-10 Diagnosis -> Allowed
        diag_res = self.client.post('/api/clinical/problems/', {
            "patient_id": self.patient.id,
            "condition_name": "Malignant neoplasm of pancreas",
            "icd10_code": "C25.9",
            "severity": ProblemSeverity.SEVERE
        }, format='json')
        self.assertEqual(diag_res.status_code, status.HTTP_201_CREATED)

        # 4. Volunteer attempts to add diagnosis -> Strictly Denied HTTP 403
        self.client.force_authenticate(user=self.volunteer)
        unauth_diag = self.client.post('/api/clinical/problems/', {
            "patient_id": self.patient.id,
            "condition_name": "Volunteer Guessed Condition",
            "icd10_code": "R69"
        }, format='json')
        self.assertEqual(unauth_diag.status_code, status.HTTP_403_FORBIDDEN)

        # 5. Cross-tenant Doctor attempts encounter for Ernakulam patient -> Denied HTTP 403
        self.client.force_authenticate(user=self.doctor_foreign)
        cross_res = self.client.post('/api/clinical/encounters/create/', {
            "patient_id": self.patient.id,
            "encounter_type": EncounterType.HOME_VISIT
        }, format='json')
        self.assertEqual(cross_res.status_code, status.HTTP_403_FORBIDDEN)

    # =========================================================================
    # LAYER 3: EMERGENCY NETWORK & DISASTER DISPATCH GATE (Phase 21)
    # =========================================================================
    def test_layer3_emergency_sos_and_nearest_ambulance_dispatch(self):
        # Create Ambulances
        amb_near = AmbulanceLocation.objects.create(
            vehicle_number="KL-07-SOS-01",
            organization=self.org_ernakulam,
            driver_name="Harikrishnan",
            driver_phone="9847108001",
            equipment_level="ALS",
            status=AmbulanceStatus.AVAILABLE,
            current_latitude=9.9850,
            current_longitude=76.3050
        )

        # Trigger Emergency SOS at Aluva (9.9816, 76.2999)
        sos_res = self.client.post('/api/network/emergency/sos/', {
            "caller_name": "Bystander Manoj",
            "caller_phone": "9847000108",
            "incident_type": IncidentType.RESPIRATORY_DISTRESS,
            "priority": IncidentPriority.CRITICAL,
            "latitude": 9.9816,
            "longitude": 76.2999,
            "district": "Ernakulam",
            "triage_notes": "Patient severely hypoxic, immediate ALS required."
        }, format='json')
        self.assertEqual(sos_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sos_res.data["dispatched_ambulance"]["vehicle_number"], "KL-07-SOS-01")

        amb_near.refresh_from_db()
        self.assertEqual(amb_near.status, AmbulanceStatus.DISPATCHED)

    # =========================================================================
    # LAYER 4: FHIR R4 / ABDM INTEROPERABILITY GATE (Phase 22)
    # =========================================================================
    def test_layer4_fhir_r4_everything_bundle_export(self):
        self.client.force_authenticate(user=self.doctor)

        # Add Vitals & Problem
        VitalsReading.objects.create(
            patient=self.patient,
            recorded_by=self.doctor.username,
            bp="122/78",
            pulse=74,
            spo2=99,
            pain_scale=2
        )
        ProblemList.objects.create(
            patient=self.patient,
            organization=self.org_ernakulam,
            diagnosed_by_doctor=self.doctor,
            condition_name="Pancreatic Cancer",
            icd10_code="C25.9"
        )

        # Request complete FHIR bundle
        res = self.client.get(f'/api/patients/{self.patient.id}/fhir/?purpose=DIRECT_TREATMENT')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["resourceType"], "Bundle")
        self.assertEqual(res.data["type"], "collection")
        
        resource_types = [e["resource"]["resourceType"] for e in res.data["entry"]]
        self.assertIn("Patient", resource_types)
        self.assertIn("Observation", resource_types)
        self.assertIn("Condition", resource_types)

    # =========================================================================
    # LAYER 5: AI CLINICAL DECISION SUPPORT & SAFETY GATE (Phase 20)
    # =========================================================================
    def test_layer5_ai_cds_safety_and_override_justification(self):
        self.client.force_authenticate(user=self.doctor)

        # Record critical vitals
        VitalsReading.objects.create(
            patient=self.patient,
            recorded_by=self.doctor.username,
            bp="80/50",
            pulse=130,
            spo2=84, # Critical hypoxia
            pain_scale=9
        )

        # 1. NEWS2 Evaluation -> High Risk
        cds_res = self.client.post(f'/api/ai/cds/evaluate/{self.patient.id}/', format='json')
        self.assertEqual(cds_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cds_res.data["risk_tier"], "HIGH")
        log_id = cds_res.data["cds_log_id"]

        # 2. Mandatory Override Justification Enforcement
        res_no_reason = self.client.post(f'/api/ai/cds/review/{log_id}/', {"status": "OVERRIDDEN"}, format='json')
        self.assertEqual(res_no_reason.status_code, status.HTTP_400_BAD_REQUEST)

        res_with_reason = self.client.post(f'/api/ai/cds/review/{log_id}/', {
            "status": "OVERRIDDEN",
            "action_taken": "Consulted on-call intensivist. Oxygen concentrator continuous feed titrated.",
            "override_reason": "Patient comfort-directed care goal."
        }, format='json')
        self.assertEqual(res_with_reason.status_code, status.HTTP_200_OK)

    # =========================================================================
    # LAYER 6: OFFLINE-FIRST FIELD SYNC & RESILIENCE GATE (Phase 23)
    # =========================================================================
    def test_layer6_offline_idempotent_sync_and_clinical_merge(self):
        self.client.force_authenticate(user=self.nurse)
        op_id = str(uuid.uuid4())

        payload = {
            "device_id": "TAB-FLUTTER-RELEASE-01",
            "operations": [
                {
                    "operation_id": op_id,
                    "entity_type": "VITALS",
                    "operation_type": "LOG_VITALS",
                    "client_timestamp": timezone.now().isoformat(),
                    "payload": {
                        "patient_id": self.patient.id,
                        "bp": "120/80",
                        "pulse": 76,
                        "spo2": 98,
                        "pain_scale": 1
                    }
                }
            ]
        }

        # 1. First push -> Applied
        res1 = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data["applied"], 1)

        # 2. Replay push -> Idempotently Ignored
        res2 = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data["duplicates"], 1)

    # =========================================================================
    # UNIFIED OPERATIONS COMMAND CENTER (Phase 24)
    # =========================================================================
    def test_command_center_telemetry_aggregation(self):
        self.client.force_authenticate(user=self.platform_admin)

        res = self.client.get('/api/platform/command-center/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["command_center"], "CareLink Kerala State Health Operations Center")
        self.assertIn("district_breakdown", res.data)
        self.assertIn("emergency_network", res.data)
        self.assertIn("clinical_backbone", res.data)
        self.assertIn("ai_cds_safety", res.data)
        self.assertIn("device_identity_trust", res.data)
        self.assertIn("offline_field_sync", res.data)
        self.assertEqual(len(res.data["district_breakdown"]), 14) # 14 Kerala districts
