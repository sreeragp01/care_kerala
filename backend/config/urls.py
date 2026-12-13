from django.contrib import admin
from django.urls import path, include

from apps.visits.sync_views import SyncPushView, SyncPullView, SyncV2PushView, SyncV2PullView

from apps.authentication.views import LivenessHealthView, ReadinessHealthView, SystemMetricsView, ObservabilityTelemetryView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/live/', LivenessHealthView.as_view(), name='health-liveness'),
    path('health/ready/', ReadinessHealthView.as_view(), name='health-readiness'),
    path('api/health/metrics/', SystemMetricsView.as_view(), name='health-metrics'),
    path('api/health/observability/', ObservabilityTelemetryView.as_view(), name='health-observability'),
    path('api/platform/', include('apps.organizations.platform_urls')),
    path('api/orgs/', include('apps.organizations.urls')),
    path('api/auth/', include('apps.authentication.urls')),
    path('api/compliance/', include('apps.patients.compliance_urls')),
    path('api/coordinator/', include('apps.patients.coordinator_urls')),
    path('api/prescriptions/', include('apps.patients.prescription_urls')),
    path('api/clinical/', include('apps.patients.clinical_workflow_urls')),
    path('api/patients/', include('apps.patients.urls')),
    path('api/visits/', include('apps.visits.urls')),
    path('api/blood-donors/', include('apps.blood_donors.urls')),
    path('api/inventory/', include('apps.inventory.urls')),
    path('api/finance/', include('apps.finance.urls')),
    path('api/ai/', include('apps.ai_services.urls')),
    path('api/alerts/', include('apps.alerts.urls')),
    path('api/network/', include('apps.network.urls')),
    path('api/sync/push/', SyncPushView.as_view(), name='sync-push'),
    path('api/sync/pull/', SyncPullView.as_view(), name='sync-pull'),
    path('api/sync/v2/push/', SyncV2PushView.as_view(), name='sync-v2-push'),
    path('api/sync/v2/pull/', SyncV2PullView.as_view(), name='sync-v2-pull'),
]





