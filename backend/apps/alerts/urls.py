from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import ClinicalAlertViewSet, UserDeviceViewSet, NotificationPreferenceViewSet
from .disaster_views import DisasterStatusView, DisasterToggleView, DisasterEvacuationListView

router = DefaultRouter()
router.register(r'devices', UserDeviceViewSet, basename='user-device')
router.register(r'preferences', NotificationPreferenceViewSet, basename='notification-preference')
router.register(r'', ClinicalAlertViewSet, basename='clinical-alert')

urlpatterns = [
    path('disaster/status/', DisasterStatusView.as_view(), name='disaster-status'),
    path('disaster/toggle/', DisasterToggleView.as_view(), name='disaster-toggle'),
    path('disaster/evacuation-list/', DisasterEvacuationListView.as_view(), name='disaster-evacuation-list'),
] + router.urls

