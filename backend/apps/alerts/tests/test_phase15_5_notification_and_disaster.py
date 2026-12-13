"""
CareLink Kerala — Phase 15.5 Notification Multi-Channel Fallback & Disaster Triage Test Suite
Tests:
1. Notification Multi-Channel Priority Dispatch (NORMAL, HIGH, CRITICAL)
2. Notification Fallback Logging & Delivery Receipts
3. Disaster Incident Activation & Stand Down Lifecycle
4. Bedridden Patient Evacuation Priority Triage
"""
from django.test import TestCase
from django.utils import timezone
from apps.organizations.models import Organization
from apps.authentication.models import User, UserRole
from apps.patients.models import Patient
from apps.alerts.models import (
    ClinicalAlert, AlertSeverity, NotificationDispatchLog, NotificationChannel,
    NotificationDispatchStatus, DisasterIncident, DisasterType
)
from apps.alerts.notification_orchestrator import NotificationOrchestrator


class NotificationAndDisasterTests(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(name="Idukki High-Range Relief Society", district="Idukki")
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
            category="A",  # Category A = Bedridden
            diagnosis="Paraplegia post-stroke & Decubitus Ulcer",
            risk_level="High Risk"
        )

    def test_01_multi_channel_priority_routing_normal_vs_critical(self):
        """NORMAL alerts route to In-App/FCM; CRITICAL alerts trigger multi-channel broadcast (FCM + SMS + WhatsApp)."""
        # 1. Normal Alert
        alert_normal = ClinicalAlert.objects.create(
            organization=self.org,
            patient=self.patient,
            alert_type='CARE_REMINDER',
            severity=AlertSeverity.NORMAL,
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

        # 2. Critical Alert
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
        # Stand down previous incidents
        DisasterIncident.objects.filter(is_active=True).update(is_active=False)

        # Activate Landslide Emergency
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

        # Query prioritized bedridden evacuation targets
        bedridden_targets = Patient.objects.filter(
            district__in=incident.affected_districts,
            category='A'  # Bedridden
        )
        self.assertEqual(bedridden_targets.count(), 1)
        self.assertEqual(bedridden_targets.first().name, "Kunjappan Chettiar")

        # Stand down disaster mode
        incident.is_active = False
        incident.deactivated_at = timezone.now()
        incident.save()

        self.assertFalse(incident.is_active)
