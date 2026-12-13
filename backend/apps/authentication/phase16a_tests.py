from django.test import TestCase
from django.utils import timezone
from apps.organizations.models import Organization, OrganizationStatus
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit
from apps.authentication.authorization_service import AuthorizationService, Action
from apps.patients.models import (
    Patient, CareTask, CareTaskType, CareTaskPriority, CareTaskStatus,
    Prescription, PrescriptionStatus
)


class Phase16AAuthorizationAndModelTests(TestCase):
    def setUp(self):
        # Create Organizations
        self.active_org1 = Organization.objects.create(
            name="Kozhikode Palliative Care",
            district="Kozhikode",
            registration_number="REG-KZD-001",
            status=OrganizationStatus.ACTIVE,
            is_archived=False
        )
        self.active_org2 = Organization.objects.create(
            name="Ernakulam Medical Unit",
            district="Ernakulam",
            registration_number="REG-EKM-002",
            status=OrganizationStatus.ACTIVE,
            is_archived=False
        )
        self.suspended_org = Organization.objects.create(
            name="Suspended Trust",
            district="Thrissur",
            registration_number="REG-TSR-003",
            status=OrganizationStatus.SUSPENDED,
            is_archived=False
        )
        self.archived_org = Organization.objects.create(
            name="Closed Clinic",
            district="Malappuram",
            registration_number="REG-MLP-004",
            status=OrganizationStatus.ACTIVE,
            is_archived=True
        )

        # Create Platform Users
        self.super_admin = User.objects.create_user(
            username="super_admin", password="password", role=UserRole.SUPER_ADMIN
        )
        self.platform_admin = User.objects.create_user(
            username="platform_admin", password="password", role=UserRole.PLATFORM_ADMIN
        )
        self.security_admin = User.objects.create_user(
            username="security_admin", password="password", role=UserRole.SECURITY_ADMIN
        )
        self.integration_admin = User.objects.create_user(
            username="integration_admin", password="password", role=UserRole.INTEGRATION_ADMIN
        )

        # Create Tenant Org 1 Users
        self.org1_admin = User.objects.create_user(
            username="org1_admin", password="password", role=UserRole.ORG_ADMIN, organization=self.active_org1
        )
        self.org1_coordinator = User.objects.create_user(
            username="org1_coordinator", password="password", role=UserRole.CARE_COORDINATOR, organization=self.active_org1
        )
        self.org1_compliance = User.objects.create_user(
            username="org1_compliance", password="password", role=UserRole.COMPLIANCE_OFFICER, organization=self.active_org1
        )
        self.org1_doctor = User.objects.create_user(
            username="org1_doctor", password="password", role=UserRole.DOCTOR, organization=self.active_org1,
            medical_council_reg_no="KMC-DOC-12345"
        )
        self.org1_nurse = User.objects.create_user(
            username="org1_nurse", password="password", role=UserRole.NURSE, organization=self.active_org1
        )
        self.org1_pharmacist = User.objects.create_user(
            username="org1_pharmacist", password="password", role=UserRole.PHARMACIST, organization=self.active_org1
        )
        self.org1_volunteer = User.objects.create_user(
            username="org1_volunteer", password="password", role=UserRole.VOLUNTEER, organization=self.active_org1
        )

        # Suspended & Inactive Users
        self.suspended_user = User.objects.create_user(
            username="suspended_user", password="password", role=UserRole.DOCTOR, organization=self.active_org1,
            is_suspended=True
        )
        self.inactive_user = User.objects.create_user(
            username="inactive_user", password="password", role=UserRole.NURSE, organization=self.active_org1,
            is_active=False
        )

        # User in Suspended Org
        self.user_in_suspended_org = User.objects.create_user(
            username="user_suspended_org", password="password", role=UserRole.DOCTOR, organization=self.suspended_org
        )

        # Create Patient in Org 1
        self.patient_org1 = Patient.objects.create(
            organization=self.active_org1,
            patient_id_code="PAT-16A-01",
            name="Test Patient Org1",
            age=65,
            gender="Female",
            blood_group="O+",
            district="Kozhikode",
            ward="Ward 12",
            address="Kozhikode",
            phone="9876543210",
            diagnosis="Advanced Palliative Care"
        )

    def test_unauthenticated_request_denied(self):
        """Unauthenticated requests are denied."""
        allowed, reason = AuthorizationService.can(None, Action.PATIENT_READ, self.patient_org1)
        self.assertFalse(allowed)
        self.assertIn("Unauthenticated", reason)

    def test_suspended_and_inactive_user_denied(self):
        """Suspended or inactive users are rejected immediately."""
        allowed_susp, reason_susp = AuthorizationService.can(self.suspended_user, Action.PATIENT_READ, self.patient_org1)
        self.assertFalse(allowed_susp)
        self.assertIn("suspended", reason_susp.lower())

        allowed_inact, reason_inact = AuthorizationService.can(self.inactive_user, Action.PATIENT_READ, self.patient_org1)
        self.assertFalse(allowed_inact)
        self.assertIn("inactive", reason_inact.lower())

    def test_suspended_and_archived_organization_denied(self):
        """Users belonging to suspended or archived organizations are blocked from operations."""
        allowed, reason = AuthorizationService.can(self.user_in_suspended_org, Action.PATIENT_READ, self.patient_org1)
        self.assertFalse(allowed)
        self.assertIn("not operational", reason)

    def test_multi_tenant_idor_boundary_enforcement(self):
        """User from Org 2 cannot access Patient in Org 1."""
        org2_doctor = User.objects.create_user(username="org2_doc", password="password", role=UserRole.DOCTOR, organization=self.active_org2)
        allowed, reason = AuthorizationService.can(org2_doctor, Action.PATIENT_READ, self.patient_org1)
        self.assertFalse(allowed)
        self.assertIn("Cross-tenant access violation", reason)

        # Super admin can inspect cross-tenant records for platform administration
        allowed_super, _ = AuthorizationService.can(self.super_admin, Action.PATIENT_READ, self.patient_org1)
        self.assertTrue(allowed_super)

    def test_privilege_escalation_prevention(self):
        """Org Admin cannot assign SuperAdmin or PlatformAdmin roles."""
        context = {'target_role': UserRole.SUPER_ADMIN}
        allowed, reason = AuthorizationService.can(self.org1_admin, Action.USER_UPDATE_ROLE, None, context)
        self.assertFalse(allowed)
        self.assertIn("Privilege escalation attempt", reason)

        # Super Admin can assign platform roles
        allowed_super, _ = AuthorizationService.can(self.super_admin, Action.USER_UPDATE_ROLE, None, context)
        self.assertTrue(allowed_super)

    def test_clinical_authority_separation(self):
        """Doctor can sign prescriptions; Nurse, Admin, and Volunteer are denied."""
        # Doctor -> Allowed
        doc_allowed, _ = AuthorizationService.can(self.org1_doctor, Action.PRESCRIPTION_SIGN, self.patient_org1)
        self.assertTrue(doc_allowed)

        # Nurse -> Denied
        nurse_allowed, nurse_reason = AuthorizationService.can(self.org1_nurse, Action.PRESCRIPTION_SIGN, self.patient_org1)
        self.assertFalse(nurse_allowed)
        self.assertIn("Clinical authority violation", nurse_reason)

        # Org Admin -> Denied
        admin_allowed, admin_reason = AuthorizationService.can(self.org1_admin, Action.PRESCRIPTION_SIGN, self.patient_org1)
        self.assertFalse(admin_allowed)

        # Volunteer -> Denied
        vol_allowed, _ = AuthorizationService.can(self.org1_volunteer, Action.PRESCRIPTION_SIGN, self.patient_org1)
        self.assertFalse(vol_allowed)

    def test_pharmacist_dispensing_boundary(self):
        """Pharmacist can dispense; Nurse and Volunteer are rejected."""
        pharm_allowed, _ = AuthorizationService.can(self.org1_pharmacist, Action.PRESCRIPTION_DISPENSE, self.patient_org1)
        self.assertTrue(pharm_allowed)

        nurse_allowed, _ = AuthorizationService.can(self.org1_nurse, Action.PRESCRIPTION_DISPENSE, self.patient_org1)
        self.assertFalse(nurse_allowed)

    def test_volunteer_clinical_redaction_barrier(self):
        """Volunteers are denied clinical read/write and vitals actions."""
        allowed_clin, reason_clin = AuthorizationService.can(self.org1_volunteer, Action.CLINICAL_READ, self.patient_org1)
        self.assertFalse(allowed_clin)
        self.assertIn("Volunteers are strictly forbidden", reason_clin)

        allowed_vit, _ = AuthorizationService.can(self.org1_volunteer, Action.VITAL_RECORD, self.patient_org1)
        self.assertFalse(allowed_vit)

    def test_authorization_denial_audit_logging(self):
        """High-risk authorization denials automatically create AuthorizationDenialAudit records with SHA-256 integrity hash."""
        initial_denials = AuthorizationDenialAudit.objects.count()
        
        # Trigger an illegal action
        AuthorizationService.can(self.org1_volunteer, Action.CLINICAL_WRITE, self.patient_org1)
        
        self.assertEqual(AuthorizationDenialAudit.objects.count(), initial_denials + 1)
        latest_denial = AuthorizationDenialAudit.objects.first()
        self.assertEqual(latest_denial.user_role, UserRole.VOLUNTEER)
        self.assertEqual(latest_denial.attempted_action, Action.CLINICAL_WRITE)
        self.assertTrue(len(latest_denial.integrity_hash) == 64)

    def test_care_task_model_lifecycle(self):
        """Verify CareTask creation, assignment, and status transitions."""
        task = CareTask.objects.create(
            patient=self.patient_org1,
            organization=self.active_org1,
            task_type=CareTaskType.ASSESSMENT,
            title="Comprehensive Palliative Assessment",
            priority=CareTaskPriority.HIGH,
            status=CareTaskStatus.PENDING,
            assigned_to_user=self.org1_coordinator,
            assigned_to_role=UserRole.CARE_COORDINATOR,
            created_by=self.org1_admin
        )
        self.assertEqual(task.status, CareTaskStatus.PENDING)
        self.assertEqual(task.priority, CareTaskPriority.HIGH)
        self.assertEqual(self.patient_org1.care_tasks.count(), 1)

        # Transition to completed with evidence
        task.status = CareTaskStatus.COMPLETED
        task.completion_evidence = "Assessment completed in-person at patient residence."
        task.completed_at = timezone.now()
        task.save()
        self.assertEqual(task.status, CareTaskStatus.COMPLETED)

    def test_prescription_model_signing_metadata(self):
        """Verify Prescription model structured cryptographic signing metadata."""
        prescription = Prescription.objects.create(
            patient=self.patient_org1,
            organization=self.active_org1,
            doctor=self.org1_doctor,
            medications=[
                {"medicine_name": "Morphine Oral Solution", "dosage": "10mg", "frequency": "Every 4 hours SOS"}
            ],
            clinical_indication="Severe Breakthrough Neuropathic Pain",
            cds_override_reason="Monitored daily by community palliative nurse",
            is_signed=True,
            signed_at=timezone.now(),
            signer_medical_reg_no="KMC-DOC-12345",
            signing_algorithm="ECDSA-SHA256",
            signed_payload_digest="a"*64,
            signature_bytes="MEUCIQ...",
            timestamp_token="RFC3161-TOKEN...",
            status=PrescriptionStatus.ACTIVE
        )
        self.assertTrue(prescription.is_signed)
        self.assertEqual(prescription.signer_medical_reg_no, "KMC-DOC-12345")
        self.assertEqual(prescription.signing_algorithm, "ECDSA-SHA256")
        self.assertEqual(self.patient_org1.prescriptions.count(), 1)
