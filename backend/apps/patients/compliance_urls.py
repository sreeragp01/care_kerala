from django.urls import path
from .compliance_views import (
    ComplianceDashboardView,
    ComplianceDenialListView,
    ComplianceAuditChainVerifyView,
    ComplianceBreakGlassListView,
    ComplianceBreakGlassReviewView,
)

urlpatterns = [
    path('dashboard/', ComplianceDashboardView.as_view(), name='compliance-dashboard'),
    path('denials/', ComplianceDenialListView.as_view(), name='compliance-denials'),
    path('audit-logs/verify-chain/', ComplianceAuditChainVerifyView.as_view(), name='compliance-audit-chain-verify'),
    path('break-glass/', ComplianceBreakGlassListView.as_view(), name='compliance-break-glass-list'),
    path('break-glass/<int:event_id>/review/', ComplianceBreakGlassReviewView.as_view(), name='compliance-break-glass-review'),
]
