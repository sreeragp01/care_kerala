from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization
from apps.patients.models import Patient, CareTask, CareTaskPriority, CareTaskStatus, CareTaskType
from apps.patients.care_task_engine import CareTaskEngine

class Phase16DCareCoordinatorTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Organizations
        self.org_a = Organization.objects.create(
            name="Kottayam Palliative Care Center",
            registration_number="KL-KTM-2026-001",
            district="Kottayam",
            status="ACTIVE"
        )
        self.org_b = Organization.objects.create(
            name="Alappuzha Community Health Center",
            registration_number="KL-ALP-2026-002",
            district="Alappuzha",
            status="ACTIVE"
        )

        # Users for Org A
        self.coordinator_a = User.objects.create_user(
            username="coord_ktm",
            email="coord_ktm@carelink.org",
            password="Password123!",
            role=UserRole.CARE_COORDINATOR,
            organization=self.org_a
        )
        self.nurse_a = User.objects.create_user(
            username="nurse_ktm",
            email="nurse_ktm@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org_a
        )
        self.doctor_a = User.objects.create_user(
            username="doctor_ktm",
            email="doc_ktm@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org_a,
            medical_council_reg_no="TCMC/54321"
        )
        self.volunteer_a = User.objects.create_user(
            username="vol_ktm",
            email="vol_ktm@carelink.org",
            password="Password123!",
            role=UserRole.VOLUNTEER,
            organization=self.org_a
        )

        # Users for Org B
        self.nurse_b = User.objects.create_user(
            username="nurse_alp",
            email="nurse_alp@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org_b
        )

        # Patient in Org A
        self.patient_a = Patient.objects.create(
            patient_id_code="KL-KTM-P001",
            name="Devaki Amma",
            age=72,
            gender="FEMALE",
            blood_group="B+",
            district="Kottayam",
            ward="Ward 5",
            address="Kottayam Town",
            phone="9847111222",
            diagnosis="Advanced Parkinson's & Palliative requirement",
            emergency_contact_name="Suresh",
            emergency_contact_phone="9847111223",
            organization=self.org_a
        )

        # Patient in Org B
        self.patient_b = Patient.objects.create(
            patient_id_code="KL-ALP-P002",
            name="Mathew Varghese",
            age=65,
            gender="MALE",
            blood_group="A+",
            district="Alappuzha",
            ward="Ward 2",
            address="Alappuzha West",
            phone="9847222333",
            diagnosis="COPD",
            emergency_contact_name="Mary",
            emergency_contact_phone="9847222334",
            organization=self.org_b
        )

    def test_01_automated_engine_registration_trigger(self):
        """CareTaskEngine triggers baseline assessment task on patient registration."""
        task = CareTaskEngine.trigger_patient_registration_task(self.patient_a, created_by=self.coordinator_a)
        self.assertIsNotNone(task.id)
        self.assertEqual(task.task_type, CareTaskType.ASSESSMENT)
        self.assertEqual(task.priority, CareTaskPriority.HIGH)
        self.assertEqual(task.status, CareTaskStatus.PENDING)
        self.assertEqual(task.assigned_to_role, UserRole.NURSE)
        self.assertEqual(task.patient, self.patient_a)

    def test_02_automated_engine_critical_vitals_trigger(self):
        """CareTaskEngine triggers critical doctor review task when vitals breach threshold."""
        task = CareTaskEngine.trigger_abnormal_vitals_task(
            patient=self.patient_a,
            vital_name="SpO2",
            value="82%",
            threshold="< 90%",
            created_by=self.nurse_a
        )
        self.assertIsNotNone(task.id)
        self.assertEqual(task.task_type, CareTaskType.DOCTOR_REVIEW)
        self.assertEqual(task.priority, CareTaskPriority.CRITICAL)
        self.assertEqual(task.status, CareTaskStatus.ESCALATED)
        self.assertTrue(task.is_escalated)
        self.assertIn("SpO2", task.title)
        self.assertEqual(task.assigned_to_role, UserRole.DOCTOR)

    def test_03_automated_engine_missed_visit_and_prescription_triggers(self):
        """CareTaskEngine triggers missed visit follow-up and prescription follow-up tasks."""
        missed_task = CareTaskEngine.trigger_missed_visit_task(self.patient_a, scheduled_date_str="2026-09-04")
        self.assertEqual(missed_task.task_type, CareTaskType.CAREGIVER_CALLBACK)
        self.assertEqual(missed_task.priority, CareTaskPriority.HIGH)

        rx_task = CareTaskEngine.trigger_prescription_task(self.patient_a, prescription_id=101, medication_summary="Morphine 10mg TDS")
        self.assertEqual(rx_task.task_type, CareTaskType.MEDICATION_FOLLOWUP)
        self.assertEqual(rx_task.priority, CareTaskPriority.MEDIUM)

    def test_04_coordinator_dashboard_metrics(self):
        """Care Coordinator can view aggregated operational dashboard."""
        # Create a few tasks
        CareTaskEngine.trigger_patient_registration_task(self.patient_a)
        CareTaskEngine.trigger_abnormal_vitals_task(self.patient_a, "BP", "190/110", "> 140/90")

        self.client.force_authenticate(user=self.coordinator_a)
        response = self.client.get('/api/coordinator/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_tasks'], 2)
        self.assertEqual(response.data['critical_tasks'], 1)
        self.assertEqual(response.data['total_monitored_patients'], 1)

    def test_05_coordinator_task_list_and_filters(self):
        """Care Coordinator can list and filter tasks by priority."""
        t1 = CareTaskEngine.trigger_patient_registration_task(self.patient_a)
        t2 = CareTaskEngine.trigger_abnormal_vitals_task(self.patient_a, "BP", "190/110", "> 140/90")

        self.client.force_authenticate(user=self.coordinator_a)
        # Filter for CRITICAL
        response = self.client.get('/api/coordinator/tasks/?priority=CRITICAL')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['tasks'][0]['id'], t2.id)

    def test_06_coordinator_create_and_assign_task(self):
        """Care Coordinator can manually create a task and assign it to a nurse."""
        self.client.force_authenticate(user=self.coordinator_a)

        # Create
        create_payload = {
            "patient_id": self.patient_a.id,
            "title": "Wound Dressing Change",
            "description": "Sacral ulcer grade 2 dressing change required.",
            "task_type": CareTaskType.NURSE_VISIT,
            "priority": CareTaskPriority.HIGH
        }
        res_create = self.client.post('/api/coordinator/tasks/create/', create_payload)
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        task_id = res_create.data['task_id']

        # Assign
        assign_payload = {
            "assigned_to_user_id": self.nurse_a.id
        }
        res_assign = self.client.patch(f'/api/coordinator/tasks/{task_id}/assign/', assign_payload)
        self.assertEqual(res_assign.status_code, status.HTTP_200_OK)
        self.assertEqual(res_assign.data['assigned_to_username'], self.nurse_a.username)

    def test_07_cross_tenant_task_assignment_blocked(self):
        """Cannot assign a task in Org A to a staff member in Org B."""
        task = CareTaskEngine.trigger_patient_registration_task(self.patient_a)

        self.client.force_authenticate(user=self.coordinator_a)
        assign_payload = {
            "assigned_to_user_id": self.nurse_b.id # In Org B
        }
        response = self.client.patch(f'/api/coordinator/tasks/{task.id}/assign/', assign_payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("another organization", response.data['error'])

    def test_08_coordinator_escalate_and_complete_task(self):
        """Care Coordinator can escalate a task, and Nurse can complete it."""
        task = CareTaskEngine.trigger_patient_registration_task(self.patient_a)

        # Coordinator escalates
        self.client.force_authenticate(user=self.coordinator_a)
        res_esc = self.client.post(f'/api/coordinator/tasks/{task.id}/escalate/', {
            "reason": "Patient symptoms worsening rapidly"
        })
        self.assertEqual(res_esc.status_code, status.HTTP_200_OK)
        self.assertEqual(res_esc.data['priority'], CareTaskPriority.CRITICAL)
        self.assertTrue(res_esc.data['is_escalated'])

        # Nurse completes
        self.client.force_authenticate(user=self.nurse_a)
        res_comp = self.client.post(f'/api/coordinator/tasks/{task.id}/complete/', {
            "completion_evidence": "Emergency home visit performed; IV fluids and analgesics administered."
        })
        self.assertEqual(res_comp.status_code, status.HTTP_200_OK)
        self.assertEqual(res_comp.data['status'], CareTaskStatus.COMPLETED)
