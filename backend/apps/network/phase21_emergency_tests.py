import json
from datetime import timedelta
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import User, UserRole
from apps.organizations.models import Organization, OrganizationStatus
from apps.network.emergency_models import (
    EmergencyIncident, IncidentPriority, IncidentType, IncidentStatus,
    AmbulanceLocation, AmbulanceStatus, IncidentDispatch
)
from apps.blood_donors.models import BloodDonor

class Phase21EmergencyNetworkTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.org = Organization.objects.create(
            name="Ernakulam Emergency & Trauma Center",
            registration_number="REG-EKM-EMERGENCY-01",
            phone="0484-2400108",
            status=OrganizationStatus.ACTIVE,
            district="Ernakulam"
        )

        self.coordinator = User.objects.create_user(
            username="emer_coord_rajesh",
            password="SecurePassword123!",
            role=UserRole.CARE_COORDINATOR,
            organization=self.org,
            email="coord.rajesh@carelink.kerala.gov.in"
        )

        # Setup 2 Ambulances
        # Near Aluva: 10.0100, 76.3500 (~6 km away)
        self.amb_near = AmbulanceLocation.objects.create(
            vehicle_number="KL-07-EM-1081",
            organization=self.org,
            driver_name="Sujith Kumar",
            driver_phone="9847111108",
            equipment_level="ALS",
            status=AmbulanceStatus.AVAILABLE,
            current_latitude=10.0100,
            current_longitude=76.3500
        )
        # Farther in Fort Kochi: 9.9650, 76.2400 (~10+ km away)
        self.amb_far = AmbulanceLocation.objects.create(
            vehicle_number="KL-07-EM-1082",
            organization=self.org,
            driver_name="Manoj Varma",
            driver_phone="9847222108",
            equipment_level="BLS",
            status=AmbulanceStatus.AVAILABLE,
            current_latitude=9.9650,
            current_longitude=76.2400
        )

    def test_emergency_sos_trigger_and_auto_dispatch(self):
        payload = {
            "caller_name": "Bystander Venu",
            "caller_phone": "9847999888",
            "incident_type": IncidentType.CARDIAC_ARREST,
            "priority": IncidentPriority.CRITICAL,
            "latitude": 9.9816,
            "longitude": 76.2999,
            "district": "Ernakulam",
            "location_address": "Near Aluva Metro Station, Ernakulam",
            "triage_notes": "Elderly patient collapsed, gasping for breath."
        }
        res = self.client.post('/api/network/emergency/sos/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        
        incident_id = res.data["incident_id"]
        incident = EmergencyIncident.objects.get(pk=incident_id)
        self.assertEqual(incident.status, IncidentStatus.DISPATCHED)
        self.assertEqual(incident.priority, IncidentPriority.CRITICAL)

        # Verify nearest ambulance was auto-dispatched (KL-07-EM-1081)
        self.assertIsNotNone(res.data["dispatched_ambulance"])
        self.assertEqual(res.data["dispatched_ambulance"]["vehicle_number"], "KL-07-EM-1081")

        self.amb_near.refresh_from_db()
        self.assertEqual(self.amb_near.status, AmbulanceStatus.DISPATCHED)

    def test_ambulance_telemetry_and_tracking(self):
        self.client.force_authenticate(user=self.coordinator)
        telemetry_payload = {
            "vehicle_number": "KL-07-EM-1081",
            "latitude": 10.0200,
            "longitude": 76.3600,
            "heading": 45.0,
            "speed_kmh": 65.5,
            "status": AmbulanceStatus.TRANSPORTING
        }
        res = self.client.post('/api/network/emergency/ambulances/', telemetry_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.amb_near.refresh_from_db()
        self.assertEqual(float(self.amb_near.current_latitude), 10.0200)
        self.assertEqual(self.amb_near.speed_kmh, 65.5)
        self.assertEqual(self.amb_near.status, AmbulanceStatus.TRANSPORTING)

        # GET active ambulances
        list_res = self.client.get('/api/network/emergency/ambulances/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(list_res.data["count"], 2)

    def test_incident_dispatch_lifecycle(self):
        self.client.force_authenticate(user=self.coordinator)
        
        # Create an open incident
        incident = EmergencyIncident.objects.create(
            caller_name="Family Member",
            caller_phone="9847555111",
            incident_type=IncidentType.PALLIATIVE_CRISIS,
            priority=IncidentPriority.HIGH,
            status=IncidentStatus.OPEN,
            district="Ernakulam"
        )

        # Coordinator manually dispatches ambulance
        dispatch_payload = {
            "incident_id": incident.id,
            "ambulance_id": self.amb_far.id,
            "notes": "ALS Mobile Unit routed with palliative emergency medication kit."
        }
        res = self.client.post('/api/network/emergency/dispatches/', dispatch_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        dispatch_id = res.data["dispatch_id"]

        dispatch = IncidentDispatch.objects.get(pk=dispatch_id)
        self.assertEqual(dispatch.dispatch_status, IncidentStatus.DISPATCHED)

        # Update to ON_SCENE
        on_scene_res = self.client.put(
            f'/api/network/emergency/dispatches/{dispatch_id}/',
            {"status": IncidentStatus.ON_SCENE, "notes": "Unit arrived at patient residence."},
            format='json'
        )
        self.assertEqual(on_scene_res.status_code, status.HTTP_200_OK)
        dispatch.refresh_from_db()
        self.assertEqual(dispatch.dispatch_status, IncidentStatus.ON_SCENE)
        self.assertIsNotNone(dispatch.arrived_at)

        # Update to RESOLVED
        resolved_res = self.client.put(
            f'/api/network/emergency/dispatches/{dispatch_id}/',
            {"status": IncidentStatus.RESOLVED, "notes": "Patient stabilized and breakthrough pain managed."},
            format='json'
        )
        self.assertEqual(resolved_res.status_code, status.HTTP_200_OK)
        dispatch.refresh_from_db()
        incident.refresh_from_db()
        self.amb_far.refresh_from_db()

        self.assertEqual(dispatch.dispatch_status, IncidentStatus.RESOLVED)
        self.assertEqual(incident.status, IncidentStatus.RESOLVED)
        self.assertEqual(self.amb_far.status, AmbulanceStatus.AVAILABLE)

    def test_emergency_blood_donor_matching(self):
        self.client.force_authenticate(user=self.coordinator)
        
        # Eligible donor (last donated 120 days ago)
        BloodDonor.objects.create(
            organization=self.org,
            name="Arun Prasad",
            blood_group="O+",
            district="Ernakulam",
            locality="Aluva",
            phone="9847111222",
            last_donation_date=(timezone.now() - timedelta(days=120)).date(),
            total_donations=5,
            is_available=True
        )

        # Ineligible donor (last donated only 20 days ago)
        BloodDonor.objects.create(
            organization=self.org,
            name="Deepak Menon",
            blood_group="O+",
            district="Ernakulam",
            locality="Kakkanad",
            phone="9847333444",
            last_donation_date=(timezone.now() - timedelta(days=20)).date(),
            total_donations=2,
            is_available=True
        )

        # Query for O+ donors in Ernakulam
        res = self.client.get('/api/network/emergency/blood-match/?blood_group=O%2B&district=Ernakulam')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["match_count"], 1)
        self.assertEqual(res.data["donors"][0]["name"], "Arun Prasad")
