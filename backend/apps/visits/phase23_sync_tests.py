import uuid
from datetime import timedelta
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.patients.models import Patient, VitalsReading
from apps.visits.models import HomeVisit, VisitStatus, SyncMutationLog, SyncOperationStatus, SyncResolutionStrategy

class Phase23OfflineSyncEngineTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.org = Organization.objects.create(
            name="Wayanad Tribal Palliative Outreach",
            registration_number="REG-WYD-TRIBAL-01",
            phone="04936-200100",
            status=OrganizationStatus.ACTIVE,
            district="Wayanad"
        )

        self.nurse = User.objects.create_user(
            username="nurse_bincy",
            password="SecurePassword123!",
            role=UserRole.NURSE,
            organization=self.org,
            email="nurse.bincy@carelink.kerala.gov.in"
        )

        self.patient = Patient.objects.create(
            name="Moideen Kutty",
            age=81,
            gender="M",
            organization=self.org,
            district="Wayanad",
            phone="9847111000",
            address="Mananthavady, Wayanad"
        )

    def test_idempotent_mutation_processing(self):
        self.client.force_authenticate(user=self.nurse)
        op_id = str(uuid.uuid4())

        payload = {
            "device_id": "TAB-FLUTTER-WYD-04",
            "operations": [
                {
                    "operation_id": op_id,
                    "entity_type": "VITALS",
                    "operation_type": "ADD_VITALS",
                    "client_timestamp": timezone.now().isoformat(),
                    "payload": {
                        "patient_id": self.patient.id,
                        "bp": "130/80",
                        "pulse": 78,
                        "spo2": 97,
                        "pain_scale": 3
                    }
                }
            ]
        }

        # First Push -> Applied
        res1 = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data["applied"], 1)
        self.assertEqual(res1.data["duplicates"], 0)
        self.assertEqual(VitalsReading.objects.filter(patient=self.patient).count(), 1)

        # Duplicate Push -> Idempotent Ignored
        res2 = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data["applied"], 0)
        self.assertEqual(res2.data["duplicates"], 1)
        self.assertEqual(res2.data["results"][0]["status"], SyncOperationStatus.IDEMPOTENT_IGNORED)
        # Verify no duplicate row created
        self.assertEqual(VitalsReading.objects.filter(patient=self.patient).count(), 1)

    def test_vitals_append_only_sync(self):
        self.client.force_authenticate(user=self.nurse)
        past_time = timezone.now() - timedelta(hours=3)

        payload = {
            "device_id": "TAB-FLUTTER-WYD-04",
            "operations": [
                {
                    "operation_id": str(uuid.uuid4()),
                    "entity_type": "VITALS",
                    "operation_type": "LOG_VITALS",
                    "client_timestamp": past_time.isoformat(),
                    "payload": {
                        "patient_id": self.patient.id,
                        "bp": "118/75",
                        "pulse": 72,
                        "spo2": 99,
                        "temperature": 98.4,
                        "pain_scale": 1
                    }
                }
            ]
        }

        res = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["applied"], 1)
        self.assertEqual(res.data["results"][0]["strategy"], SyncResolutionStrategy.APPEND_ONLY)

        vitals = VitalsReading.objects.filter(patient=self.patient).latest('id')
        self.assertEqual(vitals.pulse, 72)
        self.assertEqual(vitals.recorded_by, self.nurse.username)

    def test_visit_clinical_state_merge(self):
        self.client.force_authenticate(user=self.nurse)

        visit = HomeVisit.objects.create(
            organization=self.org,
            patient=self.patient,
            assigned_nurse_name=self.nurse.username,
            scheduled_date=timezone.now().date(),
            status=VisitStatus.SCHEDULED
        )

        payload = {
            "device_id": "TAB-FLUTTER-WYD-04",
            "operations": [
                {
                    "operation_id": str(uuid.uuid4()),
                    "entity_type": "VISIT",
                    "operation_type": "COMPLETE_VISIT",
                    "client_timestamp": timezone.now().isoformat(),
                    "payload": {
                        "visit_id": visit.id,
                        "symptoms_observed": "Mild pedal edema, good oral intake.",
                        "assessment_notes": "Patient calm, pain well managed.",
                        "care_provided": "Foot elevation, vital signs recorded, oral hygiene.",
                        "clinical_notes": "Next visit scheduled in 7 days."
                    }
                }
            ]
        }

        res = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["conflicts_resolved"], 1)

        visit.refresh_from_db()
        self.assertEqual(visit.status, VisitStatus.COMPLETED)
        self.assertEqual(visit.symptoms_observed, "Mild pedal edema, good oral intake.")

    def test_delta_pull_sync_with_since_timestamp(self):
        self.client.force_authenticate(user=self.nurse)

        # Create old vitals
        old_vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="140/90",
            pulse=88,
            spo2=95,
            recorded_by=self.nurse.username,
            recorded_at=timezone.now() - timedelta(days=5)
        )

        # Delta sync since 1 day ago
        since_time = (timezone.now() - timedelta(days=1)).isoformat()
        res = self.client.get(f'/api/sync/v2/pull/?since={since_time}')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["delta_sync"])

    def test_stale_replay_attack_prevention(self):
        self.client.force_authenticate(user=self.nurse)
        very_stale_time = timezone.now() - timedelta(days=45)

        payload = {
            "device_id": "TAB-FLUTTER-WYD-04",
            "operations": [
                {
                    "operation_id": str(uuid.uuid4()),
                    "entity_type": "VITALS",
                    "operation_type": "ADD_VITALS",
                    "client_timestamp": very_stale_time.isoformat(),
                    "payload": {
                        "patient_id": self.patient.id,
                        "bp": "120/80",
                        "pulse": 72,
                        "spo2": 98
                    }
                }
            ]
        }

        res = self.client.post('/api/sync/v2/push/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["results"][0]["status"], SyncOperationStatus.REJECTED)
        self.assertEqual(res.data["results"][0]["strategy"], SyncResolutionStrategy.REJECT_STALE)
