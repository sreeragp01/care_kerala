from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import OrganizationViewSet
from .command_center_views import HealthcareCommandCenterMetricsView

router = DefaultRouter()
router.register(r'', OrganizationViewSet, basename='organization')

urlpatterns = [
    path('admin/', include('apps.organizations.org_admin_urls')),
    path('command-center/metrics/', HealthcareCommandCenterMetricsView.as_view(), name='command-center-metrics'),
] + router.urls

