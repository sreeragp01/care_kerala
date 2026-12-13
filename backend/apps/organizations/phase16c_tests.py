from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit
from apps.organizations.models import Organization
from apps.patients.models import Patient, CareTask

class Phase16COrganizationAdminTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Create Organizations
        self.org_a = Organization.objects.create(
            name="Ernakulam General Hospital",
            registration_number="KL-EKM-2026-001",
            district="Ernakulam",
            status="ACTIVE"
        )
        self.org_b = Organization.objects.create(
            name="Kozhikode District Clinic",
            registration_number="KL-KKD-2026-002",
            district="Kozhikode",
            status="ACTIVE"
        )

        # Create Org Admins
        self.org_admin_a = User.objects.create_user(
            username="org_admin_ernakulam",
            email="admin_ekm@carelink.org",
            password="Password123!",
            role=UserRole.ORG_ADMIN,
            organization=self.org_a
        )
        self.org_admin_b = User.objects.create_user(
            username="org_admin_kozhikode",
            email="admin_kkd@carelink.org",
            password="Password123!",
            role=UserRole.ORG_ADMIN,
            organization=self.org_b
        )

        # Create Staff under Org A
        self.doctor_a = User.objects.create_user(
            username="doctor_ekm",
            email="doc_ekm@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org_a,
            department="Cardiology",
            medical_council_reg_no="TCMC/12345"
        )
        self.nurse_a = User.objects.create_user(
            username="nurse_ekm",
            email="nurse_ekm@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org_a
        )

        # Create Staff under Org B
        self.nurse_b = User.objects.create_user(
            username="nurse_kkd",
            email="nurse_kkd@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org_b
        )

        # Create some patients and care tasks for Org A
        self.patient_a = Patient.objects.create(
            patient_id_code="KL-EKM-P001",
            name="Kavitha Menon",
            age=48,
            gender="FEMALE",
            blood_group="O+",
            district="Ernakulam",
            ward="Ward 12",
            address="House 4, Kochi",
            phone="9847000001",
            diagnosis="Palliative support needed",
            emergency_contact_name="Ramesh",
            emergency_contact_phone="9847000002",
            organization=self.org_a
        )
        self.task_a1 = CareTask.objects.create(
            title="Post-op review",
            patient=self.patient_a,
            organization=self.org_a,
            task_type="POST_DISCHARGE_FOLLOW_UP",
            priority="HIGH",
            status="OPEN"
        )

    def test_01_org_admin_dashboard_success(self):
        """Org Admin can retrieve their own organization dashboard."""
        self.client.force_authenticate(user=self.org_admin_a)
        response = self.client.get('/api/orgs/admin/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['organization_id'], self.org_a.id)
        self.assertEqual(response.data['total_patients'], 1)
        self.assertEqual(response.data['active_care_tasks'], 1)
        self.assertEqual(response.data['total_staff'], 3) # org_admin_a, doctor_a, nurse_a

    def test_02_org_admin_staff_list_tenant_isolation(self):
        """Org Admin should only see staff belonging to their own organization."""
        self.client.force_authenticate(user=self.org_admin_a)
        response = self.client.get('/api/orgs/admin/staff/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        staff_ids = [s['id'] for s in response.data['staff']]
        self.assertIn(self.doctor_a.id, staff_ids)
        self.assertIn(self.nurse_a.id, staff_ids)
        self.assertNotIn(self.nurse_b.id, staff_ids) # Nurse B is in Org B

    def test_03_org_admin_can_create_clinical_staff(self):
        """Org Admin can onboard new Doctor or Care Coordinator with metadata."""
        self.client.force_authenticate(user=self.org_admin_a)
        payload = {
            "username": "coord_ekm",
            "email": "coord_ekm@carelink.org",
            "password": "SecurePassword123!",
            "role": UserRole.CARE_COORDINATOR,
            "department": "Palliative Coordination",
            "service_area": "Kochi Metro",
        }
        response = self.client.post('/api/orgs/admin/staff/create/', payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['user']['role'], UserRole.CARE_COORDINATOR)
        self.assertEqual(response.data['user']['organization_id'], self.org_a.id)

    def test_04_privilege_escalation_prevented_on_staff_create(self):
        """Org Admin cannot create a SUPER_ADMIN or PLATFORM_ADMIN account."""
        self.client.force_authenticate(user=self.org_admin_a)
        payload = {
            "username": "rogue_super_admin",
            "email": "rogue@carelink.org",
            "password": "Password123!",
            "role": UserRole.SUPER_ADMIN,
        }
        response = self.client.post('/api/orgs/admin/staff/create/', payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Privilege escalation", response.data['error'])

        # Verify critical denial audit was logged
        audit = AuthorizationDenialAudit.objects.filter(
            user=self.org_admin_a,
            attempted_action="user.create"
        ).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.severity, "CRITICAL")

    def test_05_privilege_escalation_prevented_on_staff_update(self):
        """Org Admin cannot promote an existing staff member to PLATFORM_ADMIN."""
        self.client.force_authenticate(user=self.org_admin_a)
        payload = {
            "role": UserRole.PLATFORM_ADMIN
        }
        response = self.client.patch(f'/api/orgs/admin/staff/{self.nurse_a.id}/update/', payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.nurse_a.refresh_from_db()
        self.assertEqual(self.nurse_a.role, UserRole.NURSE)

    def test_06_cross_tenant_staff_modification_denied(self):
        """Org Admin from Org A cannot modify staff from Org B."""
        self.client.force_authenticate(user=self.org_admin_a)
        payload = {
            "is_suspended": True
        }
        response = self.client.patch(f'/api/orgs/admin/staff/{self.nurse_b.id}/update/', payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Tenant isolation violation", response.data['error'])
        self.nurse_b.refresh_from_db()
        self.assertFalse(self.nurse_b.is_suspended)

    def test_07_non_admin_cannot_access_org_admin_endpoints(self):
        """Clinical and field staff (e.g., Doctor, Nurse) cannot access Org Admin endpoints."""
        self.client.force_authenticate(user=self.doctor_a)
        response = self.client.get('/api/orgs/admin/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.nurse_a)
        response = self.client.get('/api/orgs/admin/staff/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_08_suspended_org_admin_denied(self):
        """Suspended Org Admin cannot perform organization management."""
        self.org_admin_a.is_suspended = True
        self.org_admin_a.save()

        self.client.force_authenticate(user=self.org_admin_a)
        response = self.client.get('/api/orgs/admin/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_09_operational_reports_metrics(self):
        """Org Admin operational reports endpoint returns accurate aggregated task/patient metrics."""
        self.client.force_authenticate(user=self.org_admin_a)
        response = self.client.get('/api/orgs/admin/reports/operational/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_registered_patients'], 1)
        self.assertEqual(response.data['total_care_tasks'], 1)
        self.assertEqual(response.data['tasks_by_priority']['HIGH'], 1)
        self.assertEqual(response.data['tasks_by_status']['OPEN'], 1)
