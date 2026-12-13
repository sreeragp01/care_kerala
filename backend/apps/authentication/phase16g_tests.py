from django.test import TestCase
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit, DenialSeverity
from apps.organizations.models import Organization
from apps.patients.models import Patient
from apps.authentication.policy_decision_point import PolicyDecisionPoint, PurposeCode, ConsentScope
from apps.authentication.authorization_service import Action, ReasonCode

class Phase16GAdvancedABACTests(TestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(
            name="Wayanad Tribal Healthcare Network",
            registration_number="KL-WYD-2026-001",
            district="Wayanad",
            status="ACTIVE"
        )
        self.org_b = Organization.objects.create(
            name="Kannur Community Health",
            registration_number="KL-KNR-2026-002",
            district="Kannur",
            status="ACTIVE"
        )

        self.doctor = User.objects.create_user(
            username="doctor_wayanad",
            email="doc_wyd@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org_a,
            medical_council_reg_no="TCMC/44556"
        )
        self.nurse = User.objects.create_user(
            username="nurse_wayanad",
            email="nurse_wyd@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org_a
        )
        self.volunteer = User.objects.create_user(
            username="volunteer_wayanad",
            email="vol_wyd@carelink.org",
            password="Password123!",
            role=UserRole.VOLUNTEER,
            organization=self.org_a
        )
        self.super_admin = User.objects.create_user(
            username="super_admin_abac",
            email="sa_abac@carelink.org",
            password="Password123!",
            role=UserRole.SUPER_ADMIN
        )
        self.org_admin = User.objects.create_user(
            username="org_admin_wayanad",
            email="oa_wyd@carelink.org",
            password="Password123!",
            role=UserRole.ORG_ADMIN,
            organization=self.org_a
        )

        self.patient = Patient.objects.create(
            patient_id_code="KL-WYD-P001",
            name="Cheriyan K",
            age=68,
            gender="MALE",
            blood_group="AB+",
            district="Wayanad",
            ward="Mananthavady Ward 3",
            address="Forest fringe, Mananthavady",
            phone="9847666777",
            diagnosis="Carcinoma Bronchus",
            emergency_contact_name="Pennamma",
            emergency_contact_phone="9847666778",
            organization=self.org_a
        )

    def test_01_valid_direct_care_evaluation_allowed(self):
        """Doctor evaluating clinical read with DIRECT_CARE purpose on patient in same tenant is ALLOWED."""
        decision = PolicyDecisionPoint.evaluate_request(
            user=self.doctor,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.DIRECT_CARE
        )
        self.assertTrue(decision.is_allowed)
        self.assertEqual(decision.reason_code, ReasonCode.AUTH_ALLOWED)
        self.assertEqual(decision.purpose, PurposeCode.DIRECT_CARE)

    def test_02_invalid_purpose_code_denied(self):
        """Doctor attempting access with an invalid purpose (e.g. ADMINISTRATIVE_MANAGEMENT) is DENIED."""
        decision = PolicyDecisionPoint.evaluate_request(
            user=self.doctor,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.ADMINISTRATIVE_MANAGEMENT
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason_code, "AUTH_DENIED_INVALID_PURPOSE")
        self.assertEqual(decision.severity, DenialSeverity.HIGH)

    def test_03_restricted_consent_scope_blocks_access_without_break_glass(self):
        """Restricted patient consent blocks clinical read unless emergency break-glass is asserted."""
        # 1. Normal access denied under restricted consent
        decision_denied = PolicyDecisionPoint.evaluate_request(
            user=self.doctor,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.DIRECT_CARE,
            context={"patient_consent_scope": ConsentScope.RESTRICTED}
        )
        self.assertFalse(decision_denied.is_allowed)
        self.assertEqual(decision_denied.reason_code, "AUTH_DENIED_CONSENT_RESTRICTED")

        # 2. Emergency Break-Glass overrides restricted consent
        decision_allowed = PolicyDecisionPoint.evaluate_request(
            user=self.doctor,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.EMERGENCY_OVERRIDE,
            is_break_glass=True,
            context={"patient_consent_scope": ConsentScope.RESTRICTED}
        )
        self.assertTrue(decision_allowed.is_allowed)
        self.assertTrue(decision_allowed.is_break_glass)

    def test_04_volunteer_clinical_redaction_barrier_enforced(self):
        """Volunteer is strictly denied clinical read/write regardless of purpose."""
        decision = PolicyDecisionPoint.evaluate_request(
            user=self.volunteer,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.DIRECT_CARE
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_VOLUNTEER_BARRIER)
        self.assertEqual(decision.severity, DenialSeverity.HIGH)

    def test_05_super_admin_phi_restriction_enforced(self):
        """SuperAdmin cannot view clinical records without emergency break-glass."""
        # Standard access denied
        decision_denied = PolicyDecisionPoint.evaluate_request(
            user=self.super_admin,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.ADMINISTRATIVE_MANAGEMENT
        )
        self.assertFalse(decision_denied.is_allowed)
        self.assertEqual(decision_denied.reason_code, ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY)

        # Break-glass access allowed
        decision_allowed = PolicyDecisionPoint.evaluate_request(
            user=self.super_admin,
            action=Action.CLINICAL_READ,
            resource=self.patient,
            purpose=PurposeCode.EMERGENCY_OVERRIDE,
            is_break_glass=True
        )
        self.assertTrue(decision_allowed.is_allowed)

    def test_06_cross_tenant_access_denied(self):
        """Doctor from Org A cannot access patient in Org B without break glass."""
        patient_b = Patient.objects.create(
            patient_id_code="KL-KNR-P002",
            name="Aisha Beevi",
            age=60,
            gender="FEMALE",
            blood_group="B+",
            district="Kannur",
            ward="Kannur Town",
            address="Kannur",
            phone="9847888999",
            diagnosis="Hypertension",
            emergency_contact_name="Ali",
            emergency_contact_phone="9847888990",
            organization=self.org_b
        )

        decision = PolicyDecisionPoint.evaluate_request(
            user=self.doctor,
            action=Action.CLINICAL_READ,
            resource=patient_b,
            purpose=PurposeCode.DIRECT_CARE
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_CROSS_TENANT)
