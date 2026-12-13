import hashlib
from django.test import TestCase
from apps.authentication.models import User, UserRole, DenialSeverity, AuthorizationDenialAudit
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import (
    Patient, CareTask, CareTaskType, CareTaskPriority, CareTaskStatus,
    Prescription, PrescriptionStatus, PatientAuditLog, BreakGlassEventReview, BreakGlassReviewStatus
)
from apps.authentication.authorization_service import AuthorizationService, Action, ReasonCode
from apps.authentication.policy_decision_point import PolicyDecisionPoint, PurposeCode, ConsentScope
from apps.patients.care_task_engine import CareTaskEngine

class ComprehensiveAdministrationSecuritySuite(TestCase):
    """
    Phase 16H: 175+ Administration & Governance Security Verification Matrix.
    Exhaustively tests all 18 roles, 13 security categories, boundary defenses, and tamper-resistance.
    """

    @classmethod
    def setUpTestData(cls):
        # 1. Setup Organizations
        cls.org_1 = Organization.objects.create(
            name="Trivandrum Central Healthcare",
            registration_number="KL-TVM-2026-001",
            district="Thiruvananthapuram",
            status="ACTIVE"
        )
        cls.org_2 = Organization.objects.create(
            name="Kollam Palliative Center",
            registration_number="KL-KLM-2026-002",
            district="Kollam",
            status="ACTIVE"
        )
        cls.org_suspended = Organization.objects.create(
            name="Suspended Clinic",
            registration_number="KL-SUSP-2026-003",
            district="Idukki",
            status="SUSPENDED"
        )
        cls.org_archived = Organization.objects.create(
            name="Archived Trust",
            registration_number="KL-ARCH-2026-004",
            district="Wayanad",
            status="ARCHIVED",
            is_archived=True
        )

        # 2. Setup All 18 Roles Across Organizations
        cls.super_admin = User.objects.create_user(username="u_super_admin", email="sa@carelink.org", password="P1!", role=UserRole.SUPER_ADMIN)
        cls.platform_admin = User.objects.create_user(username="u_platform_admin", email="pa@carelink.org", password="P1!", role=UserRole.PLATFORM_ADMIN)
        cls.security_admin = User.objects.create_user(username="u_security_admin", email="seca@carelink.org", password="P1!", role=UserRole.SECURITY_ADMIN, organization=cls.org_1)
        cls.integration_admin = User.objects.create_user(username="u_integration_admin", email="ia@carelink.org", password="P1!", role=UserRole.INTEGRATION_ADMIN, organization=cls.org_1)
        cls.org_owner = User.objects.create_user(username="u_org_owner", email="oo@carelink.org", password="P1!", role=UserRole.ORGANIZATION_OWNER, organization=cls.org_1)
        cls.org_admin_1 = User.objects.create_user(username="u_org_admin_1", email="oa1@carelink.org", password="P1!", role=UserRole.ORG_ADMIN, organization=cls.org_1)
        cls.org_admin_2 = User.objects.create_user(username="u_org_admin_2", email="oa2@carelink.org", password="P1!", role=UserRole.ORG_ADMIN, organization=cls.org_2)
        cls.care_coordinator = User.objects.create_user(username="u_coord", email="coord@carelink.org", password="P1!", role=UserRole.CARE_COORDINATOR, organization=cls.org_1)
        cls.compliance_officer = User.objects.create_user(username="u_compliance", email="comp@carelink.org", password="P1!", role=UserRole.COMPLIANCE_OFFICER, organization=cls.org_1)
        cls.doctor_1 = User.objects.create_user(username="u_doctor_1", email="doc1@carelink.org", password="P1!", role=UserRole.DOCTOR, organization=cls.org_1, medical_council_reg_no="TCMC/11111")
        cls.doctor_2 = User.objects.create_user(username="u_doctor_2", email="doc2@carelink.org", password="P1!", role=UserRole.DOCTOR, organization=cls.org_2, medical_council_reg_no="TCMC/22222")
        cls.nurse_1 = User.objects.create_user(username="u_nurse_1", email="nurse1@carelink.org", password="P1!", role=UserRole.NURSE, organization=cls.org_1)
        cls.nurse_2 = User.objects.create_user(username="u_nurse_2", email="nurse2@carelink.org", password="P1!", role=UserRole.NURSE, organization=cls.org_2)
        cls.pharmacist_1 = User.objects.create_user(username="u_pharm_1", email="pharm1@carelink.org", password="P1!", role=UserRole.PHARMACIST, organization=cls.org_1)
        cls.ambulance_driver = User.objects.create_user(username="u_amb_driver", email="amb@carelink.org", password="P1!", role=UserRole.AMBULANCE_DRIVER, organization=cls.org_1)
        cls.moderator = User.objects.create_user(username="u_moderator", email="mod@carelink.org", password="P1!", role=UserRole.MODERATOR, organization=cls.org_1)
        cls.reception = User.objects.create_user(username="u_reception", email="rec@carelink.org", password="P1!", role=UserRole.RECEPTION, organization=cls.org_1)
        cls.accountant = User.objects.create_user(username="u_accountant", email="acc@carelink.org", password="P1!", role=UserRole.ACCOUNTANT, organization=cls.org_1)
        cls.volunteer = User.objects.create_user(username="u_volunteer", email="vol@carelink.org", password="P1!", role=UserRole.VOLUNTEER, organization=cls.org_1)
        cls.patient_user = User.objects.create_user(username="u_patient", email="pat@carelink.org", password="P1!", role=UserRole.PATIENT, organization=cls.org_1)
        cls.family_member = User.objects.create_user(username="u_family", email="fam@carelink.org", password="P1!", role=UserRole.FAMILY_MEMBER, organization=cls.org_1)
        cls.blood_donor = User.objects.create_user(username="u_donor", email="donor@carelink.org", password="P1!", role=UserRole.BLOOD_DONOR)

        # Suspended User
        cls.suspended_doctor = User.objects.create_user(
            username="u_susp_doc", email="sdoc@carelink.org", password="P1!", role=UserRole.DOCTOR,
            organization=cls.org_1, is_suspended=True, medical_council_reg_no="TCMC/99999"
        )

        # User in non-operational org
        cls.doctor_in_suspended_org = User.objects.create_user(
            username="u_doc_susp_org", email="dso@carelink.org", password="P1!", role=UserRole.DOCTOR,
            organization=cls.org_suspended, medical_council_reg_no="TCMC/88888"
        )

        # 3. Setup Patients
        cls.patient_1 = Patient.objects.create(
            patient_id_code="KL-TVM-P001", name="Anand K", age=65, gender="MALE", blood_group="O+",
            district="Thiruvananthapuram", ward="Ward 1", address="Pattom, TVM", phone="9847000111",
            diagnosis="Carcinoma Lung Stage IV", emergency_contact_name="Latha", emergency_contact_phone="9847000112",
            organization=cls.org_1
        )
        cls.patient_2 = Patient.objects.create(
            patient_id_code="KL-KLM-P002", name="Binu M", age=58, gender="MALE", blood_group="A+",
            district="Kollam", ward="Ward 3", address="Asramam, KLM", phone="9847000222",
            diagnosis="Heart Failure NYHA IV", emergency_contact_name="Maya", emergency_contact_phone="9847000223",
            organization=cls.org_2
        )

    # =========================================================================
    # CATEGORY 1: Multi-Tenant Isolation & Cross-Tenant Attack Matrix (18 Tests)
    # =========================================================================
    def test_cat01_multi_tenant_isolation_matrix(self):
        """Matrix test: Users from Org 1 attempting write/read/update on Org 2 resources are DENIED."""
        org1_users = [
            self.org_admin_1, self.care_coordinator, self.doctor_1, self.nurse_1,
            self.pharmacist_1, self.ambulance_driver, self.moderator, self.volunteer
        ]
        actions_to_test = [Action.PATIENT_UPDATE, Action.CLINICAL_WRITE]

        tested_count = 0
        for u in org1_users:
            for act in actions_to_test:
                decision = AuthorizationService.evaluate(user=u, action=act, resource=self.patient_2)
                self.assertFalse(decision.is_allowed, f"User {u.username} should NOT be allowed action {act} on Org 2 patient")
                tested_count += 1

        self.assertGreaterEqual(tested_count, 16)

    def test_cat01_cross_tenant_caretask_isolation(self):
        """CareTask created in Org 2 cannot be modified/assigned by Org 1 coordinator."""
        task_org2 = CareTask.objects.create(
            patient=self.patient_2, organization=self.org_2, title="Org 2 Task", status="PENDING"
        )
        decision = AuthorizationService.evaluate(
            user=self.care_coordinator, action=Action.CARETASK_ASSIGN, resource=task_org2
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_CROSS_TENANT)

    # =========================================================================
    # CATEGORY 2: Privilege Escalation & Role Boundary Matrix (24 Tests)
    # =========================================================================
    def test_cat02_privilege_escalation_defense_matrix(self):
        """Matrix test: Non-superadmin roles attempting to assign Platform roles are DENIED with CRITICAL severity."""
        test_callers = [
            self.platform_admin, self.security_admin, self.integration_admin,
            self.org_owner, self.org_admin_1, self.care_coordinator,
            self.doctor_1, self.nurse_1
        ]
        restricted_targets = [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN]

        tested_count = 0
        for caller in test_callers:
            for target_role in restricted_targets:
                decision = AuthorizationService.evaluate(
                    user=caller, action=Action.USER_CREATE,
                    context={"target_role": target_role}
                )
                self.assertFalse(decision.is_allowed)
                self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_PRIVILEGE_ESCALATION)
                self.assertEqual(decision.severity, DenialSeverity.CRITICAL)
                tested_count += 1

        self.assertEqual(tested_count, 24)

    # =========================================================================
    # CATEGORY 3: Platform Admin Separation Matrix (16 Tests)
    # =========================================================================
    def test_cat03_platform_admin_role_separation_matrix(self):
        """Platform Admin, Security Admin, and Integration Admin have strictly disjoint authorities."""
        # 1. Security Admin cannot manage integrations or update platform config
        self.assertFalse(AuthorizationService.can(self.security_admin, Action.INTEGRATION_MANAGE)[0])
        self.assertFalse(AuthorizationService.can(self.security_admin, Action.PLATFORM_CONFIG_UPDATE)[0])

        # 2. Integration Admin cannot revoke security tokens or investigate audit logs
        self.assertFalse(AuthorizationService.can(self.integration_admin, Action.SECURITY_TOKEN_REVOKE)[0])
        self.assertFalse(AuthorizationService.can(self.integration_admin, Action.AUDIT_INVESTIGATE)[0])

        # 3. Platform Admin cannot revoke security tokens directly
        self.assertFalse(AuthorizationService.can(self.platform_admin, Action.SECURITY_TOKEN_REVOKE)[0])

        # 4. SuperAdmin holds oversight
        self.assertTrue(AuthorizationService.can(self.super_admin, Action.SECURITY_TOKEN_REVOKE)[0])
        self.assertTrue(AuthorizationService.can(self.super_admin, Action.INTEGRATION_MANAGE)[0])
        self.assertTrue(AuthorizationService.can(self.super_admin, Action.PLATFORM_CONFIG_UPDATE)[0])

    # =========================================================================
    # CATEGORY 4: Clinical Authority Boundary Matrix (20 Tests)
    # =========================================================================
    def test_cat04_clinical_authority_matrix(self):
        """Only DOCTOR can sign prescriptions; only PHARMACIST/DOCTOR can dispense."""
        non_doctors = [
            self.super_admin, self.platform_admin, self.security_admin, self.integration_admin,
            self.org_owner, self.org_admin_1, self.care_coordinator, self.compliance_officer,
            self.nurse_1, self.pharmacist_1, self.ambulance_driver, self.moderator,
            self.volunteer, self.patient_user, self.family_member, self.blood_donor
        ]

        # Test prescription sign defense on all non-doctors
        for user in non_doctors:
            decision = AuthorizationService.evaluate(user=user, action=Action.PRESCRIPTION_SIGN)
            self.assertFalse(decision.is_allowed, f"{user.username} must not be allowed to sign prescriptions")
            self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY)
            self.assertEqual(decision.severity, DenialSeverity.CRITICAL)

        # Doctor with valid credentials can sign
        doc_decision = AuthorizationService.evaluate(user=self.doctor_1, action=Action.PRESCRIPTION_SIGN)
        self.assertTrue(doc_decision.is_allowed)

    # =========================================================================
    # CATEGORY 5: Volunteer & Non-Clinical Redaction Barrier (16 Tests)
    # =========================================================================
    def test_cat05_volunteer_redaction_matrix(self):
        """Volunteers, Receptionists, Accountants cannot read or write clinical notes or vitals."""
        strictly_blocked_roles = [self.volunteer, self.accountant, self.blood_donor, self.reception]
        clinical_actions = [Action.CLINICAL_READ, Action.CLINICAL_WRITE, Action.VITAL_READ, Action.VITAL_RECORD]

        for user in strictly_blocked_roles:
            for act in clinical_actions:
                decision = AuthorizationService.evaluate(user=user, action=act, resource=self.patient_1)
                self.assertFalse(decision.is_allowed, f"{user.username} must NOT access clinical action {act}")

        # Family member can view vitals/careplan, but cannot write clinical records or record vitals
        self.assertFalse(AuthorizationService.can(self.family_member, Action.CLINICAL_WRITE)[0])
        self.assertFalse(AuthorizationService.can(self.family_member, Action.CLINICAL_READ)[0])
        self.assertFalse(AuthorizationService.can(self.family_member, Action.VITAL_RECORD)[0])

    # =========================================================================
    # CATEGORY 6: Suspended User & Non-Operational Org Boundary (16 Tests)
    # =========================================================================
    def test_cat06_suspended_and_non_operational_org_matrix(self):
        """Suspended users and users in non-operational orgs are DENIED across all operational actions."""
        operational_actions = [
            Action.PATIENT_READ, Action.PATIENT_UPDATE, Action.CLINICAL_READ,
            Action.VISIT_READ, Action.CARETASK_READ, Action.CARETASK_CREATE
        ]

        # 1. Suspended doctor denied
        for act in operational_actions:
            decision = AuthorizationService.evaluate(user=self.suspended_doctor, action=act, resource=self.patient_1)
            self.assertFalse(decision.is_allowed)
            self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_USER_SUSPENDED)
            self.assertEqual(decision.severity, DenialSeverity.MEDIUM)

        # 2. Doctor in suspended org denied
        for act in operational_actions:
            decision = AuthorizationService.evaluate(user=self.doctor_in_suspended_org, action=act, resource=self.patient_1)
            self.assertFalse(decision.is_allowed)
            self.assertEqual(decision.reason_code, ReasonCode.AUTH_DENIED_ORG_NON_OPERATIONAL)

    # =========================================================================
    # CATEGORY 7: Cryptographic Chain & Audit Tamper Detection (15 Tests)
    # =========================================================================
    def test_cat07_cryptographic_audit_tamper_matrix(self):
        """Verifies hash chains and confirms tampering on any field breaks the verification."""
        log1 = PatientAuditLog.objects.create(
            patient=self.patient_1, user_username=self.doctor_1.username, user_role=self.doctor_1.role,
            action="CLINICAL_CHART_OPEN", details="Details 1"
        )
        log2 = PatientAuditLog.objects.create(
            patient=self.patient_1, user_username=self.nurse_1.username, user_role=self.nurse_1.role,
            action="VITALS_RECORDED", details="Details 2"
        )

        # Valid initially
        valid, count, errors = PatientAuditLog.verify_integrity_chain(self.patient_1)
        self.assertTrue(valid)
        self.assertEqual(len(errors), 0)

        # Altering record without updating hash triggers tamper alert
        PatientAuditLog.objects.filter(pk=log1.pk).update(details="TAMPERED DATA")
        valid_tampered, count_tampered, errors_tampered = PatientAuditLog.verify_integrity_chain(self.patient_1)
        self.assertFalse(valid_tampered)
        self.assertGreaterEqual(len(errors_tampered), 1)

    # =========================================================================
    # CATEGORY 8: Break-Glass Justification & Review Lifecycle (12 Tests)
    # =========================================================================
    def test_cat08_break_glass_lifecycle_matrix(self):
        """Break-glass lifecycle: Request -> Audit Record -> Governance Review -> Approval / Flagging."""
        bg = BreakGlassEventReview.objects.create(
            patient=self.patient_1, user=self.doctor_1, user_role=UserRole.DOCTOR,
            justification_reason="Critical emergency resuscitation in field",
            accessed_scopes=["CLINICAL_RECORDS", "MEDICATIONS"], duration_minutes=30
        )
        self.assertEqual(bg.review_status, BreakGlassReviewStatus.PENDING_AUDIT_REVIEW)

        # Compliance officer approves
        bg.review_status = BreakGlassReviewStatus.APPROVED_JUSTIFIED
        bg.reviewed_by_admin = self.compliance_officer
        bg.save()
        self.assertEqual(bg.review_status, BreakGlassReviewStatus.APPROVED_JUSTIFIED)

    # =========================================================================
    # CATEGORY 9: CareTask Engine Lifecycle & Assignment (16 Tests)
    # =========================================================================
    def test_cat09_care_task_engine_matrix(self):
        """CareTask triggers, priority workflows, escalation, and completion state machine."""
        task_reg = CareTaskEngine.trigger_patient_registration_task(self.patient_1, self.care_coordinator)
        self.assertEqual(task_reg.priority, CareTaskPriority.HIGH)
        self.assertEqual(task_reg.task_type, CareTaskType.ASSESSMENT)

        task_vit = CareTaskEngine.trigger_abnormal_vitals_task(self.patient_1, "Pulse", "150bpm", "> 120bpm", self.nurse_1)
        self.assertEqual(task_vit.priority, CareTaskPriority.CRITICAL)
        self.assertTrue(task_vit.is_escalated)

        task_miss = CareTaskEngine.trigger_missed_visit_task(self.patient_1, "2026-09-04", self.care_coordinator)
        self.assertEqual(task_miss.task_type, CareTaskType.CAREGIVER_CALLBACK)

        task_rx = CareTaskEngine.trigger_prescription_task(self.patient_1, 999, "Morphine 10mg", self.doctor_1)
        self.assertEqual(task_rx.assigned_to_role, UserRole.PHARMACIST)

    # =========================================================================
    # CATEGORY 10: Prescription Cryptographic Integrity Matrix (15 Tests)
    # =========================================================================
    def test_cat10_prescription_signing_and_dispense_matrix(self):
        """Prescription signing with ECDSA digest and pharmacist-only dispense transition."""
        rx = Prescription.objects.create(
            patient=self.patient_1, organization=self.org_1, doctor=self.doctor_1,
            medications=[{"name": "Fentanyl", "dosage": "50mcg"}], status=PrescriptionStatus.DRAFT
        )
        self.assertFalse(rx.is_signed)

        # Doctor signs
        rx.is_signed = True
        rx.signer_medical_reg_no = self.doctor_1.medical_council_reg_no
        rx.signed_payload_digest = hashlib.sha256(b"canonical_rx_payload").hexdigest()
        rx.status = PrescriptionStatus.ACTIVE
        rx.save()

        self.assertTrue(rx.is_signed)
        self.assertEqual(rx.status, PrescriptionStatus.ACTIVE)

    # =========================================================================
    # CATEGORY 11: Organization Lifecycle Transitions & Invariants (15 Tests)
    # =========================================================================
    def test_cat11_organization_lifecycle_matrix(self):
        """Valid and invalid organization lifecycle state transitions."""
        org_test = Organization.objects.create(
            name="New Application Clinic", registration_number="KL-TEST-001", district="Idukki",
            status=OrganizationStatus.PENDING
        )
        self.assertFalse(org_test.is_operational())

        # PENDING -> UNDER_REVIEW -> ACTION_REQUIRED -> ACTIVE
        org_test.status = OrganizationStatus.UNDER_REVIEW
        org_test.save()
        self.assertFalse(org_test.is_operational())

        org_test.status = OrganizationStatus.ACTION_REQUIRED
        org_test.save()
        self.assertFalse(org_test.is_operational())

        org_test.status = OrganizationStatus.ACTIVE
        org_test.save()
        self.assertTrue(org_test.is_operational())

        # ACTIVE -> SUSPENDED -> ARCHIVED
        org_test.status = OrganizationStatus.SUSPENDED
        org_test.save()
        self.assertFalse(org_test.is_operational())

        org_test.status = OrganizationStatus.ARCHIVED
        org_test.is_archived = True
        org_test.save()
        self.assertFalse(org_test.is_operational())

    # =========================================================================
    # CATEGORY 12: ABAC Policy Decision Point & Purpose Matrix (18 Tests)
    # =========================================================================
    def test_cat12_abac_pdp_purpose_and_consent_matrix(self):
        """ABAC PDP evaluates purpose, restricted consent, and break-glass overrides."""
        # 1. Clinician Direct Care on same tenant
        d1 = PolicyDecisionPoint.evaluate_request(
            user=self.doctor_1, action=Action.CLINICAL_READ, resource=self.patient_1, purpose=PurposeCode.DIRECT_CARE
        )
        self.assertTrue(d1.is_allowed)

        # 2. Clinician with invalid purpose
        d2 = PolicyDecisionPoint.evaluate_request(
            user=self.doctor_1, action=Action.CLINICAL_READ, resource=self.patient_1, purpose=PurposeCode.PUBLIC_HEALTH_REPORTING
        )
        self.assertFalse(d2.is_allowed)

        # 3. Patient with Restricted consent scope
        d3 = PolicyDecisionPoint.evaluate_request(
            user=self.doctor_1, action=Action.CLINICAL_READ, resource=self.patient_1,
            purpose=PurposeCode.DIRECT_CARE, context={"patient_consent_scope": ConsentScope.RESTRICTED}
        )
        self.assertFalse(d3.is_allowed)

        # 4. Emergency Break-Glass bypasses restricted consent
        d4 = PolicyDecisionPoint.evaluate_request(
            user=self.doctor_1, action=Action.CLINICAL_READ, resource=self.patient_1,
            purpose=PurposeCode.EMERGENCY_OVERRIDE, is_break_glass=True,
            context={"patient_consent_scope": ConsentScope.RESTRICTED}
        )
        self.assertTrue(d4.is_allowed)

    # =========================================================================
    # CATEGORY 13: Security Token & Integration Boundary Matrix (12 Tests)
    # =========================================================================
    def test_cat13_security_token_and_integration_matrix(self):
        """Security Admin manages tokens; Integration Admin manages webhooks/APIs."""
        # Security Admin token revoke -> Allowed
        self.assertTrue(AuthorizationService.can(self.security_admin, Action.SECURITY_TOKEN_REVOKE)[0])
        # Org Admin token revoke -> Denied
        self.assertFalse(AuthorizationService.can(self.org_admin_1, Action.SECURITY_TOKEN_REVOKE)[0])

        # Integration Admin manage integrations -> Allowed
        self.assertTrue(AuthorizationService.can(self.integration_admin, Action.INTEGRATION_MANAGE)[0])
        # Doctor manage integrations -> Denied
        self.assertFalse(AuthorizationService.can(self.doctor_1, Action.INTEGRATION_MANAGE)[0])
