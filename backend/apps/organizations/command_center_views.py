"""
CareLink Kerala — Healthcare Operations Command Center Telemetry API
Provides executive & field coordination metrics across all operational nodes.
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import UserRole
from apps.patients.models import Patient, PatientLifecycleStatus, CategoryTier, RiskLevel, CareTeam
from apps.visits.models import HomeVisit, VisitStatus
from apps.alerts.models import ClinicalAlert, AlertStatus, AlertSeverity
from apps.inventory.models import MedicineItem, EquipmentItem
from apps.blood_donors.models import BloodRequest



class HealthcareCommandCenterMetricsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        org = getattr(user, 'organization', None)

        patients_qs = Patient.objects.all()
        visits_qs = HomeVisit.objects.all()
        alerts_qs = ClinicalAlert.objects.all()
        medicines_qs = MedicineItem.objects.all()
        blood_req_qs = BloodRequest.objects.all()
        teams_qs = CareTeam.objects.all()

        # Multi-Tenant Scoping
        if user.role != UserRole.SUPER_ADMIN and org:
            patients_qs = patients_qs.filter(organization=org)
            visits_qs = visits_qs.filter(organization=org)
            alerts_qs = alerts_qs.filter(organization=org)
            medicines_qs = medicines_qs.filter(organization=org)
            blood_req_qs = blood_req_qs.filter(organization=org)
            teams_qs = teams_qs.filter(organization=org)

        today = timezone.now().date()

        # 1. Patient Demographics & Triage Metrics
        total_patients = patients_qs.count()
        cat_a_count = patients_qs.filter(category_tier=CategoryTier.CAT_A).count()
        cat_b_count = patients_qs.filter(category_tier=CategoryTier.CAT_B).count()
        cat_c_count = patients_qs.filter(category_tier=CategoryTier.CAT_C).count()
        cat_d_count = patients_qs.filter(category_tier=CategoryTier.CAT_D).count()
        high_risk_count = patients_qs.filter(risk_level=RiskLevel.HIGH).count()

        # 2. Today's Field Operations
        today_visits_qs = visits_qs.filter(scheduled_date=today)
        today_scheduled = today_visits_qs.count()
        today_completed = today_visits_qs.filter(status=VisitStatus.COMPLETED).count()
        today_in_progress = today_visits_qs.filter(status=VisitStatus.IN_PROGRESS).count()
        today_pending = today_scheduled - (today_completed + today_in_progress)

        # 3. Emergency & Clinical Alerts
        open_critical_alerts = alerts_qs.filter(
            severity=AlertSeverity.CRITICAL, 
            status__in=[AlertStatus.OPEN, AlertStatus.ACKNOWLEDGED]
        ).count()
        open_high_alerts = alerts_qs.filter(
            severity=AlertSeverity.HIGH,
            status__in=[AlertStatus.OPEN, AlertStatus.ACKNOWLEDGED]
        ).count()

        # 4. Pharmacy & Supplies Status
        low_stock_items = medicines_qs.filter(stock_quantity__lte=20).count()
        out_of_stock_items = medicines_qs.filter(stock_quantity__lte=0).count()

        # 5. Blood & Emergency Requests
        open_blood_requests = blood_req_qs.filter(status__in=['Pending', 'Active']).count()

        # 6. Active Field Teams
        active_care_teams = teams_qs.filter(is_active=True).count()

        return Response({
            "organization_name": getattr(org, 'name', 'CareLink Kerala Network - State Operations Hub'),
            "timestamp": timezone.now().isoformat(),
            "patient_metrics": {
                "total_active_patients": total_patients,
                "bedridden_category_a": cat_a_count,
                "semi_mobile_category_b": cat_b_count,
                "mobile_chronic_category_c": cat_c_count,
                "supportive_category_d": cat_d_count,
                "critical_high_risk_patients": high_risk_count
            },
            "field_operations": {
                "today_scheduled_visits": today_scheduled,
                "today_completed_visits": today_completed,
                "today_in_progress_visits": today_in_progress,
                "today_pending_visits": max(0, today_pending),
                "completion_rate_percent": round((today_completed / today_scheduled * 100), 1) if today_scheduled > 0 else 100.0,
                "active_care_teams_deployed": active_care_teams
            },
            "emergency_status": {
                "active_critical_alerts": open_critical_alerts,
                "active_high_severity_alerts": open_high_alerts,
                "pending_emergency_blood_requests": open_blood_requests,
                "system_status": "CRITICAL_ATTENTION_REQUIRED" if open_critical_alerts > 0 else "OPERATIONAL_STABLE"
            },
            "inventory_health": {
                "low_stock_medicines_count": low_stock_items,
                "out_of_stock_medicines_count": out_of_stock_items
            }
        }, status=status.HTTP_200_OK)
