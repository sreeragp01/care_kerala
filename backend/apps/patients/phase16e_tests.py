from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit, DenialSeverity
from apps.organizations.models import Organization
from apps.patients.models import Patient, PatientAuditLog, BreakGlassEventReview, BreakGlassReviewStatus

class Phase16EComplianceAuditTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Organization
        self.org = Organization.objects.create(
            name="Thrissur Palliative Network",
            registration_number="KL-TSR-2026-001",
            district="Thrissur",
            status="ACTIVE"
        )

        # Users
        self.compliance_officer = User.objects.create_user(
            username="compliance_tsr",
            email="compliance_tsr@carelink.org",
            password="Password123!",
            role=UserRole.COMPLIANCE_OFFICER,
            organization=self.org
        )
        self.security_admin = User.objects.create_user(
            username="security_admin_tsr",
            email="sec_admin@carelink.org",
            password="Password123!",
            role=UserRole.SECURITY_ADMIN,
            organization=self.org
        )
        self.doctor = User.objects.create_user(
            username="doctor_tsr",
            email="doc_tsr@carelink.org",
            password="Password123!",
            role=UserRole.DOCTOR,
            organization=self.org,
            medical_council_reg_no="TCMC/77889"
        )
        self.nurse = User.objects.create_user(
            username="nurse_tsr",
            email="nurse_tsr@carelink.org",
            password="Password123!",
            role=UserRole.NURSE,
            organization=self.org
        )

        # Patient
        self.patient = Patient.objects.create(
            patient_id_code="KL-TSR-P001",
            name="Ramanathan Nair",
            age=80,
            gender="MALE",
            blood_group="O+",
            district="Thrissur",
            ward="Ward 8",
            address="Thrissur East",
            phone="9847333444",
            diagnosis="End-stage Renal Disease",
            emergency_contact_name="Geetha",
            emergency_contact_phone="9847333445",
            organization=self.org
        )

        # Seed some Denial Audits
        self.denial_1 = AuthorizationDenialAudit.objects.create(
            user=self.nurse,
            user_role=UserRole.NURSE,
            attempted_action="prescription.sign",
            target_resource_type="Prescription",
            severity=DenialSeverity.CRITICAL,
            denial_reason="Clinical authority violation: Non-doctor cannot sign prescription",
            tenant_org_id=self.org.id,
            target_org_id=self.org.id
        )
        self.denial_2 = AuthorizationDenialAudit.objects.create(
            user=self.doctor,
            user_role=UserRole.DOCTOR,
            attempted_action="platform.config_update",
            target_resource_type="PlatformConfig",
            severity=DenialSeverity.LOW,
            denial_reason="Role DOCTOR does not hold platform config permission",
            tenant_org_id=self.org.id
        )

        # Seed a Break Glass Event
        self.bg_event = BreakGlassEventReview.objects.create(
            patient=self.patient,
            user=self.doctor,
            user_role=UserRole.DOCTOR,
            justification_reason="Emergency resuscitation protocol outside normal shift hours",
            accessed_scopes=["CLINICAL_RECORDS", "VITALS", "MEDICATIONS"],
            duration_minutes=60,
            review_status=BreakGlassReviewStatus.PENDING_AUDIT_REVIEW
        )

        # Seed valid PatientAuditLog chain
        self.audit_1 = PatientAuditLog.objects.create(
            patient=self.patient,
            user_username=self.doctor.username,
            user_role=self.doctor.role,
            action="VIEW_CLINICAL_CHART",
            details="Routine palliative review",
            ip_address="127.0.0.1"
        )
        self.audit_2 = PatientAuditLog.objects.create(
            patient=self.patient,
            user_username=self.nurse.username,
            user_role=self.nurse.role,
            action="RECORD_VITALS",
            details="Recorded BP 130/80 and SpO2 97%",
            ip_address="127.0.0.1"
        )

    def test_01_compliance_dashboard_metrics(self):
        """Compliance Officer can access compliance metrics dashboard."""
        self.client.force_authenticate(user=self.compliance_officer)
        response = self.client.get('/api/compliance/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_denials_recorded'], 2)
        self.assertEqual(response.data['denials_by_severity']['CRITICAL'], 1)
        self.assertEqual(response.data['denials_by_severity']['LOW'], 1)
        self.assertEqual(response.data['break_glass_total'], 1)
        self.assertEqual(response.data['break_glass_pending_review'], 1)
        self.assertTrue(response.data['audit_trail_chain_valid'])

    def test_02_compliance_denial_investigation_and_filter(self):
        """Compliance Officer can filter denials by severity and action."""
        self.client.force_authenticate(user=self.compliance_officer)
        response = self.client.get('/api/compliance/denials/?severity=CRITICAL')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['denials'][0]['attempted_action'], "prescription.sign")
        self.assertEqual(response.data['denials'][0]['severity'], "CRITICAL")
        self.assertTrue(len(response.data['denials'][0]['integrity_hash']) == 64)

    def test_03_cryptographic_chain_verification_tamper_detection(self):
        """Verifies cryptographic hash chain and detects database tampering."""
        self.client.force_authenticate(user=self.compliance_officer)

        # 1. Untampered verification
        res_valid = self.client.get('/api/compliance/audit-logs/verify-chain/')
        self.assertEqual(res_valid.status_code, status.HTTP_200_OK)
        self.assertTrue(res_valid.data['is_tamper_free'])
        self.assertEqual(len(res_valid.data['patient_audit_logs']['errors']), 0)

        # 2. Simulate raw DB tampering on audit_2 (modifying details without updating hash)
        PatientAuditLog.objects.filter(pk=self.audit_2.pk).update(details="MALICIOUSLY ALTERED RECORD")

        res_tampered = self.client.get('/api/compliance/audit-logs/verify-chain/')
        self.assertEqual(res_tampered.status_code, status.HTTP_200_OK)
        self.assertFalse(res_tampered.data['is_tamper_free'])
        self.assertFalse(res_tampered.data['patient_audit_logs']['is_valid'])
        self.assertGreaterEqual(len(res_tampered.data['patient_audit_logs']['errors']), 1)

    def test_04_break_glass_list_and_governance_review(self):
        """Compliance Officer can review and approve break-glass emergency access."""
        self.client.force_authenticate(user=self.compliance_officer)

        # List
        res_list = self.client.get('/api/compliance/break-glass/')
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(res_list.data['count'], 1)
        self.assertEqual(res_list.data['break_glass_events'][0]['review_status'], BreakGlassReviewStatus.PENDING_AUDIT_REVIEW)

        # Review & Approve
        review_payload = {
            "review_status": BreakGlassReviewStatus.APPROVED_JUSTIFIED,
            "notes": "Emergency resuscitation verified with hospital night duty log."
        }
        res_review = self.client.post(f'/api/compliance/break-glass/{self.bg_event.id}/review/', review_payload)
        self.assertEqual(res_review.status_code, status.HTTP_200_OK)
        self.assertEqual(res_review.data['review_status'], BreakGlassReviewStatus.APPROVED_JUSTIFIED)

        self.bg_event.refresh_from_db()
        self.assertEqual(self.bg_event.review_status, BreakGlassReviewStatus.APPROVED_JUSTIFIED)
        self.assertEqual(self.bg_event.reviewed_by_admin, self.compliance_officer)

    def test_05_unauthorized_roles_denied_compliance_access(self):
        """Doctor and Nurse cannot access compliance dashboard or investigate denials."""
        self.client.force_authenticate(user=self.doctor)
        res_doc = self.client.get('/api/compliance/dashboard/')
        self.assertEqual(res_doc.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.nurse)
        res_nurse = self.client.get('/api/compliance/denials/')
        self.assertEqual(res_nurse.status_code, status.HTTP_403_FORBIDDEN)
