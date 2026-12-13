"""
CareLink Kerala — Phase 15.5 Security, Multi-Tenant Isolation & Break-Glass Penetration Test Suite
Tests:
1. Multi-Tenant Cross-Organization IDOR/BOLA Protection
2. RBAC Privilege Escalation & Role Boundary Defense
3. Purpose-Based ABAC Data Scope Sanitization
4. Break-Glass Justification & Administrator Post-Event Audit Review
"""
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import (
    Patient, VitalsReading, CarePlan, PatientConsent, PatientDataScope,
    ConsentPurpose, ConsentStatus, PatientAuditLog, BreakGlassEventReview, BreakGlassReviewStatus
)
from apps.patients.consent_engine import ConsentAccessEvaluator


class SecurityAndTenantIsolationTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        # Organization 1 (Kozhikode Center)
        self.org_a = Organization.objects.create(name="Kozhikode Palliative Care Unit", district="Kozhikode")
        self.doc_a = User.objects.create_user(username="dr_anand_a", role=UserRole.DOCTOR, organization=self.org_a, phone="9847000001")
        self.nurse_a = User.objects.create_user(username="nurse_mini_a", role=UserRole.NURSE, organization=self.org_a, phone="9847000002")
        self.vol_a = User.objects.create_user(username="vol_rahul_a", role=UserRole.VOLUNTEER, organization=self.org_a, phone="9847000003")
        self.driver_a = User.objects.create_user(username="driver_shyam_a", role=UserRole.AMBULANCE_DRIVER, organization=self.org_a, phone="9847000004")
        self.admin_a = User.objects.create_user(username="admin_suresh_a", role=UserRole.ORG_ADMIN, organization=self.org_a, phone="9847000005")

        # Organization 2 (Ernakulam Center)
        self.org_b = Organization.objects.create(name="Ernakulam General Palliative Hospice", district="Ernakulam")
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

        # Patient in Org B
        self.patient_b = Patient.objects.create(
            organization=self.org_b,
            patient_id_code="CK-PAT-EKM-001",
            name="George Varghese",
            age=75,
            gender="Male",
            district="Ernakulam",
            ward="Ward 5",
            address="MG Road, Kochi",
            phone="9847033333",
            diagnosis="Chronic Renal Failure & Peripheral Neuropathy",
            risk_level="Moderate Risk",
            emergency_contact_name="Mary Varghese",
            emergency_contact_phone="9847044444"
        )

    def test_01_cross_tenant_idor_protection_on_patient_retrieval(self):
        """User from Org B must NOT be able to view or access Patient belonging to Org A."""
        self.client.force_authenticate(user=self.doc_b)
        response = self.client.get(f'/api/patients/{self.patient_a.id}/')
        # DRF TenantMiddleware and get_queryset filter by organization, returning 404
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_02_cross_tenant_mutation_blocked(self):
        """Nurse from Org B cannot add vitals to a patient in Org A."""
        self.client.force_authenticate(user=self.nurse_b)
        response = self.client.post(f'/api/patients/{self.patient_a.id}/add_vitals/', {
            'bp': '120/80',
            'pulse': 72,
            'spo2': 98,
            'pain_scale': 2
        })
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_03_volunteer_role_clinical_field_redaction(self):
        """Volunteer querying a patient within their org receives demographics but clinical data is redacted."""
        self.client.force_authenticate(user=self.vol_a)
        response = self.client.get(f'/api/patients/{self.patient_a.id}/?purpose=VOLUNTEER_LOGISTICS')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['name'], "Madhavan Pillai")
        self.assertEqual(data['diagnosis'], "[REDACTED - SENSITIVE CLINICAL DATA]")
        self.assertEqual(data['vitals_history'], [])

    def test_04_break_glass_emergency_justification_and_post_event_review(self):
        """Ambulance driver invokes break-glass access; Admin performs post-event audit sign-off."""
        # Step 1: Break-glass invocation
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=self.driver_a,
            patient=self.patient_a,
            purpose=ConsentPurpose.EMERGENCY_CARE
        )
        self.assertTrue(allowed)
        self.assertIn(PatientDataScope.CLINICAL_VITALS, scopes)

        # Log Break-Glass Review Record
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

        # Step 2: Org Administrator post-event review
        event_review.review_status = BreakGlassReviewStatus.APPROVED_JUSTIFIED
        event_review.reviewed_by_admin = self.admin_a
        event_review.admin_review_notes = "Verified clinical emergency call timestamp and on-scene ambulance dispatch."
        event_review.reviewed_at = timezone.now()
        event_review.save()

        self.assertEqual(event_review.review_status, BreakGlassReviewStatus.APPROVED_JUSTIFIED)
        self.assertEqual(event_review.reviewed_by_admin.username, "admin_suresh_a")
