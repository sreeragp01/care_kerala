"""
CareLink Kerala — Disaster / Mass-Casualty Emergency Operations Mode Views
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import UserRole
from apps.patients.models import Patient, CategoryTier
from apps.alerts.models import DisasterIncident, DisasterType


class DisasterStatusView(APIView):
    """Returns currently active disaster state or null if normal operations."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        active_incident = DisasterIncident.objects.filter(is_active=True).first()
        if not active_incident:
            return Response({
                "is_disaster_mode_active": False,
                "status": "NORMAL_OPERATIONS"
            }, status=status.HTTP_200_OK)

        return Response({
            "is_disaster_mode_active": True,
            "incident_id": active_incident.id,
            "title": active_incident.title,
            "disaster_type": active_incident.disaster_type,
            "description": active_incident.description,
            "affected_districts": active_incident.affected_districts,
            "affected_wards": active_incident.affected_wards,
            "evacuation_shelters": active_incident.evacuation_shelters,
            "emergency_helpline": active_incident.emergency_helpline,
            "activated_at": active_incident.activated_at.isoformat() if active_incident.activated_at else None,
        }, status=status.HTTP_200_OK)


class DisasterToggleView(APIView):
    """Allows SuperAdmin or Org Admin to activate or stand down Disaster Mode."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role not in [UserRole.SUPER_ADMIN, UserRole.ORG_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.MODERATOR]:
            return Response({"error": "Only authorized coordinators or admins can declare disaster mode."}, status=status.HTTP_403_FORBIDDEN)


        activate = request.data.get('activate', True)
        title = request.data.get('title', 'State Emergency Disaster Operation')
        disaster_type = request.data.get('disaster_type', DisasterType.FLOOD)
        districts = request.data.get('affected_districts', ['Wayanad', 'Idukki'])
        shelters = request.data.get('evacuation_shelters', [])

        if activate:
            # Stand down previous active incidents
            DisasterIncident.objects.filter(is_active=True).update(is_active=False, deactivated_at=timezone.now())

            incident = DisasterIncident.objects.create(
                title=title,
                disaster_type=disaster_type,
                description=request.data.get('description', 'Emergency disaster mobilization activated.'),
                affected_districts=districts,
                affected_wards=request.data.get('affected_wards', []),
                is_active=True,
                evacuation_shelters=shelters,
                activated_by=request.user.username,
                activated_at=timezone.now()
            )
            return Response({
                "status": "DISASTER_MODE_ACTIVATED",
                "incident_id": incident.id,
                "title": incident.title
            }, status=status.HTTP_201_CREATED)
        else:
            DisasterIncident.objects.filter(is_active=True).update(is_active=False, deactivated_at=timezone.now())
            return Response({
                "status": "NORMAL_OPERATIONS_RESTORED"
            }, status=status.HTTP_200_OK)


class DisasterEvacuationListView(APIView):
    """Generates prioritized evacuation list of bedridden (Cat A/B) patients in affected disaster zones."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        active_incident = DisasterIncident.objects.filter(is_active=True).first()
        districts = active_incident.affected_districts if active_incident else []

        patients_qs = Patient.objects.all()
        if districts:
            patients_qs = patients_qs.filter(district__in=districts)

        # Priority 1: Bedridden Category A
        cat_a_patients = patients_qs.filter(category_tier=CategoryTier.CAT_A)
        # Priority 2: Semi-mobile Category B
        cat_b_patients = patients_qs.filter(category_tier=CategoryTier.CAT_B)

        evacuation_list = []
        for p in cat_a_patients:
            evacuation_list.append({
                "patient_id": p.id,
                "name": p.name,
                "age": p.age,
                "gender": p.gender,
                "district": p.district,
                "ward": p.ward,
                "address": p.address,
                "phone": p.phone,
                "emergency_contact": f"{p.emergency_contact_name} ({p.emergency_contact_phone})",
                "tier": p.category_tier,
                "evacuation_priority": "P1_IMMEDIATE_STRETCHER_AMBULANCE",
                "medical_equipment": [eq.equipment_name for eq in p.equipment_issued.filter(status='Active')]
            })

        for p in cat_b_patients:
            evacuation_list.append({
                "patient_id": p.id,
                "name": p.name,
                "age": p.age,
                "gender": p.gender,
                "district": p.district,
                "ward": p.ward,
                "address": p.address,
                "phone": p.phone,
                "emergency_contact": f"{p.emergency_contact_name} ({p.emergency_contact_phone})",
                "tier": p.category_tier,
                "evacuation_priority": "P2_ASSISTED_VEHICLE_TRANSPORT",
                "medical_equipment": [eq.equipment_name for eq in p.equipment_issued.filter(status='Active')]
            })

        return Response({
            "disaster_active": bool(active_incident),
            "affected_districts": districts,
            "total_evacuation_priority_patients": len(evacuation_list),
            "evacuation_candidates": evacuation_list
        }, status=status.HTTP_200_OK)
