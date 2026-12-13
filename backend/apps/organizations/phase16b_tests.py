from django.test import TestCase
from rest_framework.test import APIClient
from apps.organizations.models import Organization, OrganizationStatus
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit
from apps.patients.models import Patient


class Phase16BPlatformGovernanceTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Create Platform Administrators
        self.super_admin = User.objects.create_user(
            username="super_admin_user", password="password123", role=UserRole.SUPER_ADMIN
        )
        self.platform_admin = User.objects.create_user(
            username="platform_admin_user", password="password123", role=UserRole.PLATFORM_ADMIN
        )
        self.security_admin = User.objects.create_user(
            username="security_admin_user", password="password123", role=UserRole.SECURITY_ADMIN
        )
        self.integration_admin = User.objects.create_user(
            username="integration_admin_user", password="password123", role=UserRole.INTEGRATION_ADMIN
        )

        # Create Tenant Users
        self.org1 = Organization.objects.create(
            name="Calicut General Hospital",
            district="Kozhikode",
            registration_number="REG-CAL-100",
            status=OrganizationStatus.ACTIVE,
            is_archived=False
        )
        self.org_admin = User.objects.create_user(
            username="org_admin_user", password="password123", role=UserRole.ORG_ADMIN, organization=self.org1
        )
        self.doctor = User.objects.create_user(
            username="doctor_user", password="password123", role=UserRole.DOCTOR, organization=self.org1
        )
        self.nurse = User.objects.create_user(
            username="nurse_user", password="password123", role=UserRole.NURSE, organization=self.org1
        )

        # Create a pending organization for lifecycle tests
        self.pending_org = Organization.objects.create(
            name="New Hope Clinic",
            district="Wayanad",
            registration_number="REG-WYD-200",
            status=OrganizationStatus.PENDING,
            is_archived=False
        )

        # Create a patient for clinical boundary verification
        self.patient = Patient.objects.create(
            organization=self.org1,
            patient_id_code="PAT-GOV-01",
            name="Governance Test Patient",
            age=58,
            gender="Male",
            blood_group="B+",
            district="Kozhikode",
            ward="Ward 8",
            address="Kozhikode",
            phone="9123456780",
            emergency_contact_name="Em Contact",
            emergency_contact_phone="9123456789",
            diagnosis="Chronic Palliative Care"
        )

    def test_platform_overview_telemetry_authorized(self):
        """Platform overview is accessible to all platform governance roles and returns telemetry."""
        for admin_user in [self.super_admin, self.platform_admin, self.security_admin, self.integration_admin]:
            self.client.force_authenticate(user=admin_user)
            res = self.client.get('/api/platform/overview/')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data['status'], 'OPERATIONAL')
            self.assertIn('organization_summary', res.data)
            self.assertIn('platform_metrics', res.data)

    def test_platform_overview_denied_to_tenant_users(self):
        """Tenant users (Org Admin, Doctor, Nurse) are denied access to platform overview."""
        for tenant_user in [self.org_admin, self.doctor, self.nurse]:
            self.client.force_authenticate(user=tenant_user)
            res = self.client.get('/api/platform/overview/')
            self.assertEqual(res.status_code, 403)

    def test_organization_onboarding_and_filtering(self):
        """Platform Admin can list and filter organizations, and register new organizations in PENDING state."""
        self.client.force_authenticate(user=self.platform_admin)

        # List organizations with filter
        res_list = self.client.get('/api/platform/organizations/?status=PENDING')
        self.assertEqual(res_list.status_code, 200)
        self.assertTrue(len(res_list.data) >= 1)

        # Register new organization
        res_create = self.client.post('/api/platform/organizations/', {
            'name': 'Malabar Palliative Trust',
            'district': 'Kannur',
            'registration_number': 'REG-KNR-300',
            'phone': '9847112233'
        }, format='json')
        self.assertEqual(res_create.status_code, 201)
        self.assertEqual(res_create.data['status'], OrganizationStatus.PENDING)

    def test_organization_lifecycle_state_machine_success(self):
        """Test full successful lifecycle flow: PENDING -> UNDER_REVIEW -> ACTION_REQUIRED -> ACTIVE -> SUSPENDED -> ACTIVE -> ARCHIVED."""
        self.client.force_authenticate(user=self.platform_admin)
        org_id = self.pending_org.id

        # 1. PENDING -> UNDER_REVIEW
        res1 = self.client.post(f'/api/platform/organizations/{org_id}/review/')
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.data['current_status'], OrganizationStatus.UNDER_REVIEW)

        # 2. UNDER_REVIEW -> ACTION_REQUIRED
        res2 = self.client.post(f'/api/platform/organizations/{org_id}/request-action/', {'notes': 'Upload medical license'}, format='json')
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.data['current_status'], OrganizationStatus.ACTION_REQUIRED)

        # 3. ACTION_REQUIRED -> ACTIVE (Approve)
        res3 = self.client.post(f'/api/platform/organizations/{org_id}/approve/')
        self.assertEqual(res3.status_code, 200)
        self.assertEqual(res3.data['current_status'], OrganizationStatus.ACTIVE)
        self.assertTrue(res3.data['is_operational'])

        # 4. ACTIVE -> SUSPENDED
        res4 = self.client.post(f'/api/platform/organizations/{org_id}/suspend/', {'notes': 'Compliance audit inspection'}, format='json')
        self.assertEqual(res4.status_code, 200)
        self.assertEqual(res4.data['current_status'], OrganizationStatus.SUSPENDED)
        self.assertFalse(res4.data['is_operational'])

        # 5. SUSPENDED -> ACTIVE (Reactivate)
        res5 = self.client.post(f'/api/platform/organizations/{org_id}/reactivate/')
        self.assertEqual(res5.status_code, 200)
        self.assertEqual(res5.data['current_status'], OrganizationStatus.ACTIVE)

        # 6. ACTIVE -> ARCHIVED
        res6 = self.client.post(f'/api/platform/organizations/{org_id}/archive/')
        self.assertEqual(res6.status_code, 200)
        self.assertEqual(res6.data['current_status'], OrganizationStatus.ARCHIVED)
        self.assertTrue(res6.data['is_archived'])
        self.assertFalse(res6.data['is_operational'])

    def test_invalid_organization_lifecycle_transition_rejected(self):
        """Illegal state transitions (e.g. PENDING -> ARCHIVED directly) are rejected with 400."""
        self.client.force_authenticate(user=self.platform_admin)
        org_id = self.pending_org.id

        # Direct archive from PENDING is illegal
        res = self.client.post(f'/api/platform/organizations/{org_id}/archive/')
        self.assertEqual(res.status_code, 400)
        self.assertIn("Illegal state transition", res.data['error'])

    def test_missing_notes_on_suspend_or_request_action_rejected(self):
        """Suspending or requesting action without notes returns 400 Bad Request."""
        self.client.force_authenticate(user=self.platform_admin)
        org_id = self.org1.id

        # Suspend without notes -> Bad Request
        res = self.client.post(f'/api/platform/organizations/{org_id}/suspend/', {})
        self.assertEqual(res.status_code, 400)
        self.assertIn("notes/reason is required", res.data['error'])

    def test_platform_config_role_separation(self):
        """PlatformAdmin and SuperAdmin can update config; SecurityAdmin and tenant users are rejected."""
        # Platform Admin -> Allowed
        self.client.force_authenticate(user=self.platform_admin)
        res_plat = self.client.post('/api/platform/config/', {'feature_flags': {'enable_ai_triage': False}}, format='json')
        self.assertEqual(res_plat.status_code, 200)

        # Security Admin -> Forbidden from updating general platform feature flags
        self.client.force_authenticate(user=self.security_admin)
        res_sec = self.client.post('/api/platform/config/', {'feature_flags': {'enable_ai_triage': True}}, format='json')
        self.assertEqual(res_sec.status_code, 403)

        # Org Admin -> Forbidden
        self.client.force_authenticate(user=self.org_admin)
        res_org = self.client.get('/api/platform/config/')
        self.assertEqual(res_org.status_code, 403)

    def test_security_admin_token_revocation_boundary(self):
        """SecurityAdmin and SuperAdmin can revoke user sessions; PlatformAdmin and tenant users are denied."""
        # Security Admin revoking user session -> Allowed
        self.client.force_authenticate(user=self.security_admin)
        res_sec = self.client.post('/api/platform/security/revoke-tokens/', {
            'user_id': self.doctor.id,
            'reason': 'Compromised credential reported'
        }, format='json')
        self.assertEqual(res_sec.status_code, 200)
        self.doctor.refresh_from_db()
        self.assertTrue(self.doctor.is_suspended)

        # Platform Admin attempting token revocation -> Forbidden
        self.client.force_authenticate(user=self.platform_admin)
        res_plat = self.client.post('/api/platform/security/revoke-tokens/', {
            'user_id': self.nurse.id,
            'reason': 'Attempt by platform admin'
        }, format='json')
        self.assertEqual(res_plat.status_code, 403)

    def test_integration_admin_connector_boundary(self):
        """IntegrationAdmin can manage API gateways; SecurityAdmin is denied."""
        # Integration Admin -> Allowed
        self.client.force_authenticate(user=self.integration_admin)
        res_int = self.client.post('/api/platform/integrations/config/', {
            'gateways': {'whatsapp_gateway': 'ACTIVE'}
        }, format='json')
        self.assertEqual(res_int.status_code, 200)

        # Security Admin -> Forbidden from integration configs
        self.client.force_authenticate(user=self.security_admin)
        res_sec = self.client.post('/api/platform/integrations/config/', {
            'gateways': {'whatsapp_gateway': 'DISABLED'}
        }, format='json')
        self.assertEqual(res_sec.status_code, 403)

    def test_super_admin_clinical_record_restriction(self):
        """SuperAdmin cannot view patient clinical charts or add clinical vitals without break-glass."""
        from apps.authentication.authorization_service import AuthorizationService, Action
        allowed_clin, reason_clin = AuthorizationService.can(self.super_admin, Action.CLINICAL_WRITE, self.patient)
        self.assertFalse(allowed_clin)
        self.assertIn("Clinical authority violation", reason_clin)

        # Clinical read without break-glass -> Denied
        allowed_read, reason_read = AuthorizationService.can(self.super_admin, Action.CLINICAL_READ, self.patient)
        self.assertFalse(allowed_read)
        self.assertIn("SuperAdmin is restricted", reason_read)
