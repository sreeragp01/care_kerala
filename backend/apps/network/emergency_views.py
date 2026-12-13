import math
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.network.emergency_models import (
    EmergencyIncident, IncidentPriority, IncidentType, IncidentStatus,
    AmbulanceLocation, AmbulanceStatus, IncidentDispatch
)
from apps.patients.models import Patient
from apps.blood_donors.models import BloodDonor
from apps.authentication.models import UserRole
from apps.authentication.authorization_service import ReasonCode

def haversine_distance_km(lat1, lon1, lat2, lon2):
    """
    Calculate geodesic distance between two points in kilometers.
    """
    R = 6371.0 # Earth radius in km
    dlat = math.radians(float(lat2) - float(lat1))
    dlon = math.radians(float(lon2) - float(lon1))
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(float(lat1))) * math.cos(math.radians(float(lat2))) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 2)


class EmergencySOSTriggerView(APIView):
    """
    Triggers an immediate Emergency SOS incident, ranks nearby ambulances,
    and returns immediate response instructions.
    """
    permission_classes = [permissions.AllowAny] # Public / bystander / app emergency trigger

    def post(self, request):
        caller_name = request.data.get('caller_name', 'Anonymous SOS')
        caller_phone = request.data.get('caller_phone', '108')
        incident_type = request.data.get('incident_type', IncidentType.GENERAL_SOS)
        priority = request.data.get('priority', IncidentPriority.CRITICAL)
        latitude = request.data.get('latitude', 9.9816)
        longitude = request.data.get('longitude', 76.2999)
        district = request.data.get('district', 'Ernakulam')
        location_address = request.data.get('location_address', 'Kerala Location')
        triage_notes = request.data.get('triage_notes', 'Immediate SOS button pressed.')
        patient_id = request.data.get('patient_id')

        patient = Patient.objects.filter(pk=patient_id).first() if patient_id else None

        incident = EmergencyIncident.objects.create(
            patient=patient,
            caller_name=caller_name,
            caller_phone=caller_phone,
            incident_type=incident_type,
            priority=priority,
            status=IncidentStatus.OPEN,
            latitude=latitude,
            longitude=longitude,
            location_address=location_address,
            district=district,
            triage_notes=triage_notes,
            created_by=request.user if request.user.is_authenticated else None
        )

        # Search nearest available ambulances
        available_ambulances = AmbulanceLocation.objects.filter(
            status=AmbulanceStatus.AVAILABLE
        )
        ranked_ambulances = []
        for amb in available_ambulances:
            dist = haversine_distance_km(latitude, longitude, amb.current_latitude, amb.current_longitude)
            ranked_ambulances.append({
                "ambulance_id": amb.id,
                "vehicle_number": amb.vehicle_number,
                "driver_name": amb.driver_name,
                "driver_phone": amb.driver_phone,
                "equipment_level": amb.equipment_level,
                "distance_km": dist,
                "estimated_eta_minutes": max(5, int(dist * 2.5)) # ~25-30 km/h average city transit
            })

        ranked_ambulances.sort(key=lambda x: x["distance_km"])

        # Auto-dispatch nearest ambulance if available
        dispatched_ambulance = None
        if ranked_ambulances:
            nearest = ranked_ambulances[0]
            amb_obj = AmbulanceLocation.objects.get(pk=nearest["ambulance_id"])
            amb_obj.status = AmbulanceStatus.DISPATCHED
            amb_obj.save()

            incident.status = IncidentStatus.DISPATCHED
            incident.save()

            dispatch = IncidentDispatch.objects.create(
                incident=incident,
                ambulance=amb_obj,
                dispatch_status=IncidentStatus.DISPATCHED,
                eta_minutes=nearest["estimated_eta_minutes"],
                notes=f"Auto-dispatched nearest {amb_obj.equipment_level} unit {amb_obj.vehicle_number}."
            )
            dispatched_ambulance = {
                "dispatch_id": dispatch.id,
                "vehicle_number": amb_obj.vehicle_number,
                "driver_name": amb_obj.driver_name,
                "driver_phone": amb_obj.driver_phone,
                "eta_minutes": dispatch.eta_minutes
            }

        return Response({
            "message": f"Emergency SOS #{incident.id} registered successfully.",
            "incident_id": incident.id,
            "priority": incident.priority,
            "status": incident.status,
            "dispatched_ambulance": dispatched_ambulance,
            "nearby_ambulances_count": len(ranked_ambulances),
            "nearest_units": ranked_ambulances[:3]
        }, status=status.HTTP_201_CREATED)


class AmbulanceTelemetryView(APIView):
    """
    Fleet telemetry feed: POST updates GPS coordinate/status, GET returns active fleet.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        status_filter = request.query_params.get('status')
        qs = AmbulanceLocation.objects.all()
        if status_filter:
            qs = qs.filter(status=status_filter)

        ambulances = [
            {
                "id": a.id,
                "vehicle_number": a.vehicle_number,
                "driver_name": a.driver_name,
                "driver_phone": a.driver_phone,
                "status": a.status,
                "equipment_level": a.equipment_level,
                "latitude": float(a.current_latitude),
                "longitude": float(a.current_longitude),
                "heading": a.heading,
                "speed_kmh": a.speed_kmh,
                "last_heartbeat_at": a.last_heartbeat_at.isoformat()
            }
            for a in qs
        ]
        return Response({"ambulances": ambulances, "count": len(ambulances)}, status=status.HTTP_200_OK)

    def post(self, request):
        vehicle_number = request.data.get('vehicle_number')
        if not vehicle_number:
            return Response({"error": "vehicle_number is required."}, status=status.HTTP_400_BAD_REQUEST)

        ambulance, created = AmbulanceLocation.objects.get_or_create(
            vehicle_number=vehicle_number,
            defaults={
                "driver_name": request.data.get('driver_name', 'Staff Driver'),
                "driver_phone": request.data.get('driver_phone', '9847000000'),
                "equipment_level": request.data.get('equipment_level', 'ALS')
            }
        )

        if 'latitude' in request.data:
            ambulance.current_latitude = request.data['latitude']
        if 'longitude' in request.data:
            ambulance.current_longitude = request.data['longitude']
        if 'heading' in request.data:
            ambulance.heading = request.data['heading']
        if 'speed_kmh' in request.data:
            ambulance.speed_kmh = request.data['speed_kmh']
        if 'status' in request.data:
            ambulance.status = request.data['status']

        ambulance.save()

        return Response({
            "message": f"Telemetry updated for {ambulance.vehicle_number}.",
            "vehicle_number": ambulance.vehicle_number,
            "status": ambulance.status,
            "latitude": float(ambulance.current_latitude),
            "longitude": float(ambulance.current_longitude)
        }, status=status.HTTP_200_OK)


class IncidentDispatchView(APIView):
    """
    Dispatches and tracks emergency response units.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        incident_id = request.data.get('incident_id')
        ambulance_id = request.data.get('ambulance_id')
        responder_id = request.data.get('responder_id')
        notes = request.data.get('notes', '')

        incident = get_object_or_404(EmergencyIncident, pk=incident_id)
        ambulance = AmbulanceLocation.objects.filter(pk=ambulance_id).first() if ambulance_id else None

        dispatch = IncidentDispatch.objects.create(
            incident=incident,
            ambulance=ambulance,
            responder_id=responder_id if responder_id else None,
            dispatched_by=request.user,
            dispatch_status=IncidentStatus.DISPATCHED,
            notes=notes
        )

        incident.status = IncidentStatus.DISPATCHED
        incident.save()

        if ambulance:
            ambulance.status = AmbulanceStatus.DISPATCHED
            ambulance.save()

        return Response({
            "message": f"Dispatch #{dispatch.id} recorded for Incident #{incident.id}.",
            "dispatch_id": dispatch.id,
            "status": dispatch.dispatch_status
        }, status=status.HTTP_201_CREATED)

    def put(self, request, dispatch_id):
        dispatch = get_object_or_404(IncidentDispatch, pk=dispatch_id)
        new_status = request.data.get('status')
        notes = request.data.get('notes')

        if new_status:
            dispatch.dispatch_status = new_status
            if new_status == IncidentStatus.ON_SCENE and not dispatch.arrived_at:
                dispatch.arrived_at = timezone.now()
            elif new_status == IncidentStatus.RESOLVED and not dispatch.completed_at:
                dispatch.completed_at = timezone.now()
                dispatch.incident.status = IncidentStatus.RESOLVED
                dispatch.incident.resolved_at = timezone.now()
                dispatch.incident.save()

                if dispatch.ambulance:
                    dispatch.ambulance.status = AmbulanceStatus.AVAILABLE
                    dispatch.ambulance.save()

        if notes:
            dispatch.notes += f"\n[{timezone.now().strftime('%H:%M')}] {notes}"

        dispatch.save()

        return Response({
            "message": f"Dispatch #{dispatch.id} updated to {dispatch.dispatch_status}.",
            "dispatch_id": dispatch.id,
            "status": dispatch.dispatch_status,
            "arrived_at": dispatch.arrived_at.isoformat() if dispatch.arrived_at else None,
            "completed_at": dispatch.completed_at.isoformat() if dispatch.completed_at else None
        }, status=status.HTTP_200_OK)


class EmergencyBloodMatchView(APIView):
    """
    Disaster & Emergency Blood Matcher: Finds active, eligible blood donors in radius.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        blood_group = request.query_params.get('blood_group')
        district = request.query_params.get('district')

        if not blood_group:
            return Response({"error": "blood_group is required (e.g. O+, A-, B+)."}, status=status.HTTP_400_BAD_REQUEST)

        donors_qs = BloodDonor.objects.filter(
            blood_group=blood_group,
            is_available=True
        )
        if district:
            donors_qs = donors_qs.filter(district__iexact=district)

        eligible_donors = [d for d in donors_qs if d.is_eligible][:20]

        results = [
            {
                "id": d.id,
                "name": d.name,
                "blood_group": d.blood_group,
                "district": d.district,
                "locality": d.locality,
                "phone": d.phone,
                "total_donations": d.total_donations,
                "last_donation_date": d.last_donation_date.isoformat(),
            }
            for d in eligible_donors
        ]

        return Response({
            "blood_group": blood_group,
            "match_count": len(results),
            "donors": results
        }, status=status.HTTP_200_OK)
