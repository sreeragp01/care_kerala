from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit, DenialSeverity
from apps.organizations.models import Organization
from apps.patients.models import Patient, Prescription, PrescriptionStatus, CareTask, CareTaskType

class Phase16FClinicalAuthorityPrescriptionTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Organization
        self.org = Organization.objects.create(
            name="Palakkad Palliative Care Trust",
            registration_number="KL-PLK-2026-001",
            district="Palakkad",
            status="ACTIVE"
        )

        # Users
        self.doctor = User.objects.create_user(
            username="doctor_palakkad",
            email="doc_plk@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org,
            medical_council_reg_no="TCMC/99881"
        )
        self.doctor_unregistered = User.objects.create_user(
            username="doctor_unregistered",
            email="doc_unreg@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org,
            medical_council_reg_no="" # Missing registration number
        )
        self.pharmacist = User.objects.create_user(
            username="pharmacist_palakkad",
            email="pharm_plk@carelink.org",
            password="Password123!",
            role=UserRole.PHARMACIST,
            organization=self.org
        )
        self.nurse = User.objects.create_user(
            username="nurse_palakkad",
            email="nurse_plk@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org
        )
        self.super_admin = User.objects.create_user(
            username="superadmin_user",
            email="sa@carelink.org",
            password="Password123!",
            role=UserRole.SUPER_ADMIN
        )
        self.org_admin = User.objects.create_user(
            username="org_admin_palakkad",
            email="oa_plk@carelink.org",
            password="Password123!",
            role=UserRole.ORG_ADMIN,
            organization=self.org
        )

        # Patient
        self.patient = Patient.objects.create(
            patient_id_code="KL-PLK-P001",
            name="Madhavan Nair",
            age=75,
            gender="MALE",
            blood_group="A+",
            district="Palakkad",
            ward="Ward 10",
            address="Chittur Road, Palakkad",
            phone="9847555666",
            diagnosis="Carcinoma Pancreas with severe breakthrough pain",
            emergency_contact_name="Lalitha",
            emergency_contact_phone="9847555667",
            organization=self.org
        )

    def test_01_doctor_create_and_cryptographically_sign_prescription(self):
        """Doctor can create draft prescription and cryptographically sign it."""
        self.client.force_authenticate(user=self.doctor)

        # 1. Create Draft
        create_payload = {
            "patient_id": self.patient.id,
            "medications": [
                {"name": "Morphine Sulfate", "dosage": "10mg", "frequency": "Every 4 hours", "duration_days": 14},
                {"name": "Paracetamol", "dosage": "650mg", "frequency": "TDS", "duration_days": 14}
            ],
            "clinical_indication": "Palliative pain management for metastatic pancreatic cancer",
            "cds_alerts_acknowledged": ["OPIOID_INTERACTION_CHECK_PASSED"]
        }
        res_create = self.client.post('/api/prescriptions/create/', create_payload, format='json')
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        rx_id = res_create.data['prescription_id']
        self.assertEqual(res_create.data['status'], PrescriptionStatus.DRAFT)
        self.assertFalse(res_create.data['is_signed'])

        # 2. Cryptographically Sign
        res_sign = self.client.post(f'/api/prescriptions/{rx_id}/sign/')
        self.assertEqual(res_sign.status_code, status.HTTP_200_OK)
        self.assertTrue(res_sign.data['is_signed'])
        self.assertEqual(res_sign.data['signer_medical_reg_no'], "TCMC/99881")
        self.assertTrue(len(res_sign.data['signed_payload_digest']) == 64)
        self.assertEqual(res_sign.data['status'], PrescriptionStatus.ACTIVE)

        # 3. Verify automated CareTask generated for pharmacy
        task = CareTask.objects.filter(patient=self.patient, task_type=CareTaskType.MEDICATION_FOLLOWUP).first()
        self.assertIsNotNone(task)
        self.assertEqual(task.assigned_to_role, UserRole.PHARMACIST)
        self.assertIn("Morphine Sulfate", task.description)

    def test_02_pharmacist_dispenses_signed_prescription(self):
        """Pharmacist can dispense an active signed prescription."""
        # Create and sign prescription
        rx = Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor,
            medications=[{"name": "Morphine Sulfate", "dosage": "10mg"}],
            is_signed=True,
            signer_medical_reg_no="TCMC/99881",
            signed_payload_digest="a"*64,
            status=PrescriptionStatus.ACTIVE
        )

        self.client.force_authenticate(user=self.pharmacist)
        res_disp = self.client.post(f'/api/prescriptions/{rx.id}/dispense/', {
            "dispense_notes": "Batch #MF-982 dispensed. Patient counseling on sedation provided."
        })
        self.assertEqual(res_disp.status_code, status.HTTP_200_OK)
        self.assertEqual(res_disp.data['status'], PrescriptionStatus.DISPENSED)
        self.assertEqual(res_disp.data['dispensed_by'], self.pharmacist.username)

        rx.refresh_from_db()
        self.assertEqual(rx.status, PrescriptionStatus.DISPENSED)
        self.assertEqual(rx.dispensed_by_pharmacist, self.pharmacist)

    def test_03_non_doctor_cannot_create_or_sign_prescription_critical_audit(self):
        """Non-doctor roles (SuperAdmin, OrgAdmin, Nurse) are strictly forbidden from creating/signing prescriptions."""
        # SuperAdmin attempts create
        self.client.force_authenticate(user=self.super_admin)
        res_sa = self.client.post('/api/prescriptions/create/', {
            "patient_id": self.patient.id,
            "medications": [{"name": "Tramadol", "dosage": "50mg"}]
        }, format='json')
        self.assertEqual(res_sa.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Clinical authority violation", res_sa.data['error'])

        # Nurse attempts create
        self.client.force_authenticate(user=self.nurse)
        res_nurse = self.client.post('/api/prescriptions/create/', {
            "patient_id": self.patient.id,
            "medications": [{"name": "Tramadol", "dosage": "50mg"}]
        }, format='json')
        self.assertEqual(res_nurse.status_code, status.HTTP_403_FORBIDDEN)

        # OrgAdmin attempts sign
        rx = Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor,
            medications=[{"name": "Tramadol", "dosage": "50mg"}],
            status=PrescriptionStatus.DRAFT
        )
        self.client.force_authenticate(user=self.org_admin)
        res_oa = self.client.post(f'/api/prescriptions/{rx.id}/sign/')
        self.assertEqual(res_oa.status_code, status.HTTP_403_FORBIDDEN)

        # Verify CRITICAL audit logged
        audit = AuthorizationDenialAudit.objects.filter(
            user=self.org_admin,
            attempted_action="prescription.sign"
        ).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.severity, DenialSeverity.CRITICAL)

    def test_04_doctor_without_registration_cannot_sign(self):
        """Doctor lacking medical council registration number cannot sign prescriptions."""
        rx = Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor_unregistered,
            medications=[{"name": "Fentanyl Patch", "dosage": "25mcg"}],
            status=PrescriptionStatus.DRAFT
        )
        self.client.force_authenticate(user=self.doctor_unregistered)
        response = self.client.post(f'/api/prescriptions/{rx.id}/sign/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Medical council registration number is required", response.data['error'])
        rx.refresh_from_db()
        self.assertFalse(rx.is_signed)

    def test_05_pharmacist_cannot_dispense_unsigned_draft(self):
        """Pharmacist cannot dispense an unsigned draft prescription."""
        rx = Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor,
            medications=[{"name": "Morphine", "dosage": "10mg"}],
            is_signed=False,
            status=PrescriptionStatus.DRAFT
        )
        self.client.force_authenticate(user=self.pharmacist)
        response = self.client.post(f'/api/prescriptions/{rx.id}/dispense/', {
            "dispense_notes": "Attempted dispense."
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unsigned", response.data['error'])

    def test_06_non_pharmacist_cannot_dispense(self):
        """Nurse or Admin cannot dispense medications."""
        rx = Prescription.objects.create(
            patient=self.patient,
            organization=self.org,
            doctor=self.doctor,
            medications=[{"name": "Morphine", "dosage": "10mg"}],
            is_signed=True,
            status=PrescriptionStatus.ACTIVE
        )
        self.client.force_authenticate(user=self.nurse)
        response = self.client.post(f'/api/prescriptions/{rx.id}/dispense/', {})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
