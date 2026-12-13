"""
CareLink Kerala — Patient Health Risk Timeline API
Generates a comprehensive chronological timeline of patient events:
Vitals recordings, Clinical anomalies, Care Plan changes, Visits, Medication changes, and CDS Alerts.
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from apps.patients.models import Patient, VitalsReading, PatientAuditLog
from apps.visits.models import HomeVisit
from apps.alerts.models import ClinicalAlert
from apps.patients.consent_engine import ConsentAccessEvaluator
from apps.patients.models import PatientDataScope, ConsentPurpose


class PatientRiskTimelineView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({"error": "Patient not found"}, status=status.HTTP_404_NOT_FOUND)

        # Consent Check
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=request.user,
            patient=patient,
            purpose=ConsentPurpose.DIRECT_TREATMENT,
            requested_scope=PatientDataScope.CLINICAL_VITALS
        )

        if not allowed:
            return Response({"error": f"Access Denied: {reason}"}, status=status.HTTP_403_FORBIDDEN)

        timeline_events = []

        # 1. Vitals Readings & Alerts
        for v in patient.vitals_history.all().order_by('-recorded_at')[:20]:
            is_critical = False
            tags = []
            if v.spo2 and v.spo2 < 90:
                is_critical = True
                tags.append(f"SpO2 Critical ({v.spo2}%)")
            if v.pain_scale >= 7:
                tags.append(f"Severe Pain ({v.pain_scale}/10)")
            if v.bp and ('/' in v.bp):
                try:
                    sys_bp = int(v.bp.split('/')[0].strip())
                    if sys_bp >= 160 or sys_bp <= 90:
                        tags.append(f"BP Anomaly ({v.bp})")
                except Exception:
                    pass

            timeline_events.append({
                "event_type": "VITALS_READING",
                "timestamp": v.recorded_at.isoformat(),
                "title": f"Vitals Recorded: BP {v.bp} | SpO2 {v.spo2}%",
                "description": f"Pulse: {v.pulse} bpm | Temp: {v.temperature}°F | Pain: {v.pain_scale}/10",
                "severity": "CRITICAL" if is_critical else ("WARNING" if tags else "NORMAL"),
                "recorded_by": v.recorded_by,
                "tags": tags,
                "vitals_data": {
                    "bp": v.bp,
                    "spo2": v.spo2,
                    "pulse": v.pulse,
                    "temperature": float(v.temperature),
                    "pain_scale": v.pain_scale,
                    "respiratory_rate": v.respiratory_rate,
                    "blood_sugar": v.blood_sugar
                }
            })

        # 2. Home Visits Completed
        visits = HomeVisit.objects.filter(patient=patient).order_by('-scheduled_date')[:10]
        for visit in visits:
            timeline_events.append({
                "event_type": "HOME_VISIT",
                "timestamp": visit.scheduled_date.isoformat(),
                "title": f"Home Visit: {visit.nurse_name}",
                "description": f"Status: {visit.status} | Priority: {visit.priority_tier} | Notes: {visit.notes or 'Routine palliative checkup'}",
                "severity": "NORMAL" if visit.status == 'COMPLETED' else "WARNING",
                "recorded_by": visit.nurse_name,
                "tags": [visit.status, visit.priority_tier]
            })

        # 3. Clinical Alerts
        alerts = ClinicalAlert.objects.filter(patient=patient).order_by('-created_at')[:10]
        for alert in alerts:
            timeline_events.append({
                "event_type": "CLINICAL_ALERT",
                "timestamp": alert.created_at.isoformat(),
                "title": f"Alert: {alert.title}",
                "description": alert.message,
                "severity": alert.severity,
                "recorded_by": "System Clinical Monitor",
                "tags": [alert.alert_type, alert.status]
            })

        # Sort timeline chronologically (newest first)
        timeline_events.sort(key=lambda x: x["timestamp"], reverse=True)

        return Response({
            "patient_id": patient.id,
            "patient_name": patient.name,
            "patient_code": patient.patient_id_code,
            "current_risk_level": patient.risk_level,
            "category_tier": patient.category_tier,
            "total_events": len(timeline_events),
            "timeline": timeline_events
        }, status=status.HTTP_200_OK)
