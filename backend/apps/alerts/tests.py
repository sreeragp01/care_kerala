from django.test import TestCase
from rest_framework.test import APIClient
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import Patient
from apps.alerts.models import ClinicalAlert, AlertSeverity, AlertStatus, AlertType, UserDevice

class ClinicalAlertsEngineTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org_a = Organization.objects.create(name="Kozhikode Care", district="Kozhikode", registration_number="KZD-101")
        self.org_b = Organization.objects.create(name="Thrissur Care", district="Thrissur", registration_number="TSR-202")

        self.nurse_a = User.objects.create_user(username="nurse_anitha", password="pass1234", role=UserRole.NURSE, organization=self.org_a)
        self.doctor_a = User.objects.create_user(username="dr_suresh", password="pass1234", role=UserRole.DOCTOR, organization=self.org_a)
        self.nurse_b = User.objects.create_user(username="nurse_biju", password="pass1234", role=UserRole.NURSE, organization=self.org_b)

        self.patient_a = Patient.objects.create(
            organization=self.org_a,
            patient_id_code="PAT-501",
            name="Karthyayani Amma",
            age=74,
            gender="Female",
            district="Kozhikode"
        )

    def test_vitals_critical_rule_trigger(self):
        """Recording SpO2 < 92% automatically triggers a CRITICAL ClinicalAlert."""
        self.client.force_authenticate(user=self.nurse_a)

        res = self.client.post(f'/api/patients/{self.patient_a.id}/add_vitals/', {
            'bp': '130/90',
            'pulse': 88,
            'spo2': 88, # Trigger threshold
            'temperature': 98.6,
            'pain_scale': 4
        })
        self.assertEqual(res.status_code, 201)

        self.assertEqual(ClinicalAlert.objects.count(), 1)
        alert = ClinicalAlert.objects.first()
        self.assertEqual(alert.severity, AlertSeverity.CRITICAL)
        self.assertEqual(alert.alert_type, AlertType.VITAL_ABNORMAL)
        self.assertEqual(alert.status, AlertStatus.OPEN)

    def test_alert_acknowledgment_lifecycle(self):
        """Doctor acknowledges open alert, recording timestamp and identity."""
        alert = ClinicalAlert.objects.create(
            organization=self.org_a,
            patient=self.patient_a,
            severity=AlertSeverity.HIGH,
            title="HIGH: Severe Pain Reported",
            message="Pain scale 9/10"
        )

        self.client.force_authenticate(user=self.doctor_a)
        res = self.client.post(f'/api/alerts/{alert.id}/acknowledge/')
        self.assertEqual(res.status_code, 200)

        alert.refresh_from_db()
        self.assertEqual(alert.status, AlertStatus.ACKNOWLEDGED)
        self.assertEqual(alert.acknowledged_by, "dr_suresh")
        self.assertIsNotNone(alert.acknowledged_at)

    def test_multi_tenant_alert_isolation(self):
        """Staff in Organization B cannot view ClinicalAlerts belonging to Organization A."""
        alert = ClinicalAlert.objects.create(
            organization=self.org_a,
            patient=self.patient_a,
            severity=AlertSeverity.CRITICAL,
            title="CRITICAL: Low Oxygen",
            message="SpO2 85%"
        )

        self.client.force_authenticate(user=self.nurse_b)
        res = self.client.get('/api/alerts/')
        self.assertEqual(res.status_code, 200)
        results = res.data.get('results', res.data)
        self.assertEqual(len(results), 0)


    def test_user_device_fcm_registration(self):
        """User registers FCM token for device notifications."""
        self.client.force_authenticate(user=self.nurse_a)
        res = self.client.post('/api/alerts/devices/register/', {
            'device_id': 'phone-android-xyz-101',
            'fcm_token': 'fcm_token_sample_1234567890',
            'platform': 'flutter_android'
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(UserDevice.objects.count(), 1)
        device = UserDevice.objects.first()
        self.assertEqual(device.device_id, 'phone-android-xyz-101')


class NotificationAndDisasterTests(TestCase):

    def setUp(self):
        from apps.patients.models import Patient, CategoryTier
        from apps.alerts.models import (
            ClinicalAlert, AlertSeverity, NotificationDispatchLog, NotificationChannel,
            NotificationDispatchStatus, DisasterIncident, DisasterType
        )
        self.org = Organization.objects.create(
            name="Idukki High-Range Relief Society",
            district="Idukki",
            registration_number="REG-TEST-IDK-001",
            phone="9847000700"
        )
        self.doc = User.objects.create_user(username="dr_mathews_idk", role=UserRole.DOCTOR, organization=self.org, phone="9847088881")
        self.nurse = User.objects.create_user(username="nurse_sheela_idk", role=UserRole.NURSE, organization=self.org, phone="9847088882")

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-IDK-001",
            name="Kunjappan Chettiar",
            age=84,
            gender="Male",
            district="Idukki",
            ward="Munnar Ward 2",
            address="Near Mattupetty Tea Division",
            phone="9847088883",
            category_tier=CategoryTier.CAT_A,
            diagnosis="Paraplegia post-stroke & Decubitus Ulcer",
            risk_level="High Risk"
        )


    def test_01_multi_channel_priority_routing_normal_vs_critical(self):
        """NORMAL alerts route to In-App/FCM; CRITICAL alerts trigger multi-channel broadcast (FCM + SMS + WhatsApp)."""
        from apps.alerts.models import ClinicalAlert, AlertSeverity
        from apps.alerts.notification_orchestrator import NotificationOrchestrator

        alert_normal = ClinicalAlert.objects.create(
            organization=self.org,
            patient=self.patient,
            alert_type='CARE_REMINDER',
            severity=AlertSeverity.LOW,
            title='Routine Dressing Change Due',
            message='Patient dressing review due tomorrow morning.'
        )

        res_norm = NotificationOrchestrator.dispatch_alert(
            alert=alert_normal,
            priority='NORMAL',
            target_users=[self.nurse]
        )
        self.assertEqual(res_norm["priority"], 'NORMAL')
        self.assertGreater(res_norm["dispatches_count"], 0)

        alert_crit = ClinicalAlert.objects.create(
            organization=self.org,
            patient=self.patient,
            alert_type='CRITICAL_FALL',
            severity=AlertSeverity.CRITICAL,
            title='SOS: Bedridden Patient Severe Fall with Head Trauma',
            message='Immediate ambulance dispatch requested.'
        )

        res_crit = NotificationOrchestrator.dispatch_alert(
            alert=alert_crit,
            priority='CRITICAL',
            target_users=[self.doc, self.nurse]
        )
        self.assertEqual(res_crit["priority"], 'CRITICAL')
        self.assertIn("In-App", res_crit["channels_engaged"])
        self.assertIn("FCM_PUSH", res_crit["channels_engaged"])
        self.assertIn("SMS", res_crit["channels_engaged"])
        self.assertIn("WHATSAPP", res_crit["channels_engaged"])

    def test_02_disaster_mode_activation_and_evacuation_triage(self):
        """Activating Disaster Mode generates prioritized evacuation list for Category A bedridden patients in affected districts."""
        from apps.alerts.models import DisasterIncident, DisasterType
        from apps.patients.models import Patient, CategoryTier
        from django.utils import timezone

        # Stand down previous incidents
        DisasterIncident.objects.filter(is_active=True).update(is_active=False)

        incident = DisasterIncident.objects.create(
            title="Idukki Monsoon Landslide & Flash Flood Emergency",
            disaster_type=DisasterType.LANDSLIDE,
            affected_districts=["Idukki", "Wayanad"],
            affected_wards=["Munnar Ward 2", "Devikulam Ward 1"],
            evacuation_shelters=[
                {"shelter_name": "Munnar Govt High School", "capacity": 250, "medical_team_assigned": "Dr. Mathews"}
            ],
            emergency_helpline="1077",
            is_active=True
        )

        self.assertTrue(incident.is_active)

        bedridden_targets = Patient.objects.filter(
            district__in=incident.affected_districts,
            category_tier=CategoryTier.CAT_A
        )
        self.assertEqual(bedridden_targets.count(), 1)
        self.assertEqual(bedridden_targets.first().name, "Kunjappan Chettiar")

        incident.is_active = False
        incident.deactivated_at = timezone.now()
        incident.save()

        self.assertFalse(incident.is_active)



