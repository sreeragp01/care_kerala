import hashlib
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.authentication.models import AuthorizationDenialAudit, DenialSeverity
from apps.patients.models import PatientAuditLog, BreakGlassEventReview, BreakGlassReviewStatus
from apps.authentication.permissions import CanPerformAction

class ComplianceDashboardView(APIView):
    """
    Healthcare Compliance & Audit Telemetry Dashboard.
    Presents denial distribution, break-glass reviews, and cryptographic chain status.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('audit.read')]

    def get(self, request):
        user = request.user
        org = user.organization

        # Filter by tenant if user is bound to an organization (unless super_admin/security_admin)
        denials_qs = AuthorizationDenialAudit.objects.all()
        breakglass_qs = BreakGlassEventReview.objects.all()

        if user.role not in ['SUPER_ADMIN', 'SECURITY_ADMIN'] and org:
            denials_qs = denials_qs.filter(tenant_org_id=org.id)
            breakglass_qs = breakglass_qs.filter(patient__organization=org)

        # Denials by severity
        severity_stats = {
            "CRITICAL": denials_qs.filter(severity=DenialSeverity.CRITICAL).count(),
            "HIGH": denials_qs.filter(severity=DenialSeverity.HIGH).count(),
            "MEDIUM": denials_qs.filter(severity=DenialSeverity.MEDIUM).count(),
            "LOW": denials_qs.filter(severity=DenialSeverity.LOW).count(),
        }

        # Denials by reason
        reason_stats = {}
        for item in denials_qs.values('denial_reason'):
            r = item['denial_reason']
            reason_stats[r] = reason_stats.get(r, 0) + 1

        # Break-glass reviews
        bg_pending = breakglass_qs.filter(review_status=BreakGlassReviewStatus.PENDING_AUDIT_REVIEW).count()
        bg_approved = breakglass_qs.filter(review_status=BreakGlassReviewStatus.APPROVED_JUSTIFIED).count()
        bg_flagged = breakglass_qs.filter(review_status=BreakGlassReviewStatus.FLAGGED_POTENTIAL_MISUSE).count()

        # Audit Chain Quick Check
        is_chain_valid, total_logs, errors = PatientAuditLog.verify_integrity_chain()

        return Response({
            "total_denials_recorded": denials_qs.count(),
            "denials_by_severity": severity_stats,
            "break_glass_total": breakglass_qs.count(),
            "break_glass_pending_review": bg_pending,
            "break_glass_approved": bg_approved,
            "break_glass_flagged_misuse": bg_flagged,
            "audit_trail_chain_valid": is_chain_valid,
            "audit_trail_logs_verified": total_logs,
            "audit_chain_errors_count": len(errors),
        }, status=status.HTTP_200_OK)


class ComplianceDenialListView(APIView):
    """
    Detailed audit stream of access denials for security investigation.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('audit.investigate')]

    def get(self, request):
        user = request.user
        org = user.organization

        qs = AuthorizationDenialAudit.objects.all()
        if user.role not in ['SUPER_ADMIN', 'SECURITY_ADMIN'] and org:
            qs = qs.filter(tenant_org_id=org.id)

        severity = request.query_params.get('severity')
        action_name = request.query_params.get('attempted_action')
        user_role = request.query_params.get('user_role')

        if severity:
            qs = qs.filter(severity=severity)
        if action_name:
            qs = qs.filter(attempted_action=action_name)
        if user_role:
            qs = qs.filter(user_role=user_role)

        denials_data = [
            {
                "id": d.id,
                "user_id": d.user_id,
                "username": d.user.username if d.user else "Anonymous",
                "user_role": d.user_role,
                "attempted_action": d.attempted_action,
                "target_resource_type": d.target_resource_type,
                "target_resource_id": d.target_resource_id,
                "severity": d.severity,
                "denial_reason": d.denial_reason,
                "tenant_org_id": d.tenant_org_id,
                "target_org_id": d.target_org_id,
                "ip_address": d.ip_address,
                "timestamp": d.timestamp.isoformat() if d.timestamp else None,
                "integrity_hash": d.integrity_hash,
            }
            for d in qs[:100]
        ]

        return Response({
            "denials": denials_data,
            "count": len(denials_data)
        }, status=status.HTTP_200_OK)


class ComplianceAuditChainVerifyView(APIView):
    """
    Cryptographically verifies the SHA-256 tamper-evident integrity hash chain across audit entries.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('audit.verify_integrity')]

    def get(self, request):
        # 1. Verify PatientAuditLog Chain
        patient_chain_valid, patient_logs_count, patient_errors = PatientAuditLog.verify_integrity_chain()

        # 2. Verify AuthorizationDenialAudit records integrity
        denials = AuthorizationDenialAudit.objects.all().order_by('id')
        denial_errors = []
        for d in denials:
            payload = f"{d.user_role}|{d.attempted_action}|{d.target_resource_type}|{d.target_resource_id}|{d.severity}|{d.denial_reason}|{d.tenant_org_id}|{d.target_org_id}"
            recomputed = hashlib.sha256(payload.encode('utf-8')).hexdigest()
            if d.integrity_hash != recomputed:
                denial_errors.append(f"Tampered Denial record #{d.id}: stored hash '{d.integrity_hash}' != recomputed '{recomputed}'")

        overall_valid = patient_chain_valid and (len(denial_errors) == 0)

        return Response({
            "is_tamper_free": overall_valid,
            "patient_audit_logs": {
                "is_valid": patient_chain_valid,
                "verified_count": patient_logs_count,
                "errors": patient_errors
            },
            "denial_audit_logs": {
                "is_valid": len(denial_errors) == 0,
                "verified_count": denials.count(),
                "errors": denial_errors
            },
            "verified_at": timezone.now().isoformat()
        }, status=status.HTTP_200_OK)


class ComplianceBreakGlassListView(APIView):
    """
    Lists emergency break-glass sessions for compliance review.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('breakglass.review')]

    def get(self, request):
        user = request.user
        org = user.organization

        qs = BreakGlassEventReview.objects.all()
        if user.role not in ['SUPER_ADMIN', 'SECURITY_ADMIN'] and org:
            qs = qs.filter(patient__organization=org)

        status_filter = request.query_params.get('review_status')
        if status_filter:
            qs = qs.filter(review_status=status_filter)

        events_data = [
            {
                "id": ev.id,
                "patient_id": ev.patient_id,
                "patient_name": ev.patient.name,
                "user_id": ev.user_id,
                "username": ev.user.username if ev.user else "Unknown",
                "user_role": ev.user_role,
                "justification_reason": ev.justification_reason,
                "accessed_scopes": ev.accessed_scopes,
                "duration_minutes": ev.duration_minutes,
                "review_status": ev.review_status,
                "reviewed_by_admin": ev.reviewed_by_admin.username if ev.reviewed_by_admin else None,
                "admin_review_notes": ev.admin_review_notes,
                "reviewed_at": ev.reviewed_at.isoformat() if ev.reviewed_at else None,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in qs[:100]
        ]

        return Response({"break_glass_events": events_data, "count": len(events_data)}, status=status.HTTP_200_OK)


class ComplianceBreakGlassReviewView(APIView):
    """
    Submits a governance review verdict on an emergency break-glass session.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('breakglass.review')]

    def post(self, request, event_id):
        event = get_object_or_404(BreakGlassEventReview, pk=event_id)

        review_status = request.data.get('review_status')
        if review_status not in [BreakGlassReviewStatus.APPROVED_JUSTIFIED, BreakGlassReviewStatus.FLAGGED_POTENTIAL_MISUSE]:
            return Response({
                "error": f"Invalid review_status. Must be one of {[BreakGlassReviewStatus.APPROVED_JUSTIFIED, BreakGlassReviewStatus.FLAGGED_POTENTIAL_MISUSE]}"
            }, status=status.HTTP_400_BAD_REQUEST)

        notes = request.data.get('notes', '')

        event.review_status = review_status
        event.admin_review_notes = notes
        event.reviewed_by_admin = request.user
        event.reviewed_at = timezone.now()
        event.save()

        return Response({
            "message": f"Break-glass event #{event.id} marked as {review_status}.",
            "event_id": event.id,
            "review_status": event.review_status,
            "reviewed_by": request.user.username,
            "reviewed_at": event.reviewed_at.isoformat(),
        }, status=status.HTTP_200_OK)
