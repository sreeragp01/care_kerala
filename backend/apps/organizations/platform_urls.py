from django.urls import path
from .platform_views import (
    PlatformOverviewView,
    PlatformOrganizationListView,
    PlatformOrganizationLifecycleView,
    PlatformConfigView,
    SecurityTokenRevocationView,
    IntegrationManagementView,
    PlatformHealthTelemetryView,
    UnifiedCommandCenterView,
    ProductionOperationsDashboardView
)

urlpatterns = [
    path('overview/', PlatformOverviewView.as_view(), name='platform-overview'),
    path('command-center/', UnifiedCommandCenterView.as_view(), name='platform-command-center'),
    path('operations/dashboard/', ProductionOperationsDashboardView.as_view(), name='platform-operations-dashboard'),
    path('health/', PlatformHealthTelemetryView.as_view(), name='platform-health'),
    path('config/', PlatformConfigView.as_view(), name='platform-config'),
    path('organizations/', PlatformOrganizationListView.as_view(), name='platform-org-list'),
    path('organizations/<int:pk>/<str:lifecycle_action>/', PlatformOrganizationLifecycleView.as_view(), name='platform-org-lifecycle'),
    path('security/revoke-tokens/', SecurityTokenRevocationView.as_view(), name='platform-security-revoke'),
    path('integrations/status/', IntegrationManagementView.as_view(), name='platform-integrations-status'),
    path('integrations/config/', IntegrationManagementView.as_view(), name='platform-integrations-config'),
]

