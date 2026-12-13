from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from apps.authentication.models import User, UserRole, UserDevice, SecurityEventAudit, SecurityEventType
from apps.organizations.models import Organization

class Phase18AuthenticationDeviceSecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org = Organization.objects.create(
            name="Ernakulam Community Health",
            registration_number="KL-EKM-2026-DEV",
            district="Ernakulam",
            status="ACTIVE"
        )
        self.user = User.objects.create_user(
            username="nurse_lekha",
            email="lekha@carelink.org",
            password="SecurePassword123!",
            role=UserRole.NURSE,
            organization=self.org
        )
        self.compliance_officer = User.objects.create_user(
            username="comp_officer",
            email="comp@carelink.org",
            password="SecurePassword123!",
            role=UserRole.COMPLIANCE_OFFICER,
            organization=self.org
        )

    def test_01_new_device_login_triggers_mfa_challenge(self):
        """First login from unknown device triggers MFA challenge and creates un-trusted device record."""
        payload = {
            "username": "nurse_lekha",
            "password": "SecurePassword123!",
            "device_id": "DEVICE-TABLET-001",
            "device_model": "Samsung Galaxy Tab Active4",
            "os_name": "Android",
            "os_version": "14"
        }
        response = self.client.post('/api/auth/device-login/', payload)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data.get('mfa_required'))
        self.assertEqual(response.data.get('device_id'), "DEVICE-TABLET-001")

        # Verify device in DB
        device = UserDevice.objects.filter(user=self.user, device_id="DEVICE-TABLET-001").first()
        self.assertIsNotNone(device)
        self.assertFalse(device.is_trusted)

        # Verify SecurityEventAudit logged
        event = SecurityEventAudit.objects.filter(user=self.user, event_type=SecurityEventType.MFA_CHALLENGE).first()
        self.assertIsNotNone(event)
        self.assertTrue(len(event.integrity_hash) == 64)

    def test_02_mfa_verification_marks_device_trusted(self):
        """Submitting valid OTP marks device as trusted and issues JWT tokens."""
        # Create un-trusted device
        UserDevice.objects.create(
            user=self.user,
            device_id="DEVICE-TABLET-001",
            device_model="Samsung Tab",
            is_trusted=False
        )

        otp_payload = {
            "username": "nurse_lekha",
            "device_id": "DEVICE-TABLET-001",
            "otp": "123456"
        }
        response = self.client.post('/api/auth/device-mfa/verify/', otp_payload)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertTrue(response.data['device']['is_trusted'])

        device = UserDevice.objects.get(user=self.user, device_id="DEVICE-TABLET-001")
        self.assertTrue(device.is_trusted)

    def test_03_trusted_device_login_succeeds_directly(self):
        """Login from a pre-verified trusted device returns JWT tokens directly without MFA."""
        UserDevice.objects.create(
            user=self.user,
            device_id="DEVICE-TRUSTED-PHONE",
            device_model="Pixel 8",
            is_trusted=True
        )

        payload = {
            "username": "nurse_lekha",
            "password": "SecurePassword123!",
            "device_id": "DEVICE-TRUSTED-PHONE"
        }
        response = self.client.post('/api/auth/device-login/', payload)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertFalse(response.data.get('mfa_required', False))

    def test_04_blocked_device_is_rejected(self):
        """Login from a blocked device is strictly rejected."""
        UserDevice.objects.create(
            user=self.user,
            device_id="DEVICE-STOLEN",
            device_model="Lost iPad",
            is_trusted=False,
            is_blocked=True
        )

        payload = {
            "username": "nurse_lekha",
            "password": "SecurePassword123!",
            "device_id": "DEVICE-STOLEN"
        }
        response = self.client.post('/api/auth/device-login/', payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data.get('reason_code'), "AUTH_DENIED_DEVICE_BLOCKED")

    def test_05_user_can_list_and_revoke_device(self):
        """Authenticated user can list devices and revoke an active device."""
        device = UserDevice.objects.create(
            user=self.user,
            device_id="DEVICE-TO-REVOKE",
            device_model="Old Phone",
            is_trusted=True
        )

        self.client.force_authenticate(user=self.user)
        # List
        res_list = self.client.get('/api/auth/devices/')
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(res_list.data['count'], 1)

        # Revoke
        res_revoke = self.client.post(f'/api/auth/devices/{device.id}/revoke/')
        self.assertEqual(res_revoke.status_code, status.HTTP_200_OK)
        self.assertTrue(res_revoke.data['is_blocked'])

        device.refresh_from_db()
        self.assertTrue(device.is_blocked)
        self.assertFalse(device.is_trusted)

    def test_06_security_events_audit_accessible_by_compliance(self):
        """Compliance officer can review tamper-sealed security event audits."""
        SecurityEventAudit.objects.create(
            user=self.user,
            user_role=self.user.role,
            event_type=SecurityEventType.DEVICE_REGISTERED,
            device_id="DEV-100",
            ip_address="192.168.1.5",
            details="Field tablet registered"
        )

        self.client.force_authenticate(user=self.compliance_officer)
        response = self.client.get('/api/auth/security-events/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['events'][0]['event_type'], SecurityEventType.DEVICE_REGISTERED)
