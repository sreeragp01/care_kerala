from django.urls import path
from .emergency_views import (
    EmergencySOSTriggerView,
    AmbulanceTelemetryView,
    IncidentDispatchView,
    EmergencyBloodMatchView
)

urlpatterns = [
    path('sos/', EmergencySOSTriggerView.as_view(), name='emergency-sos-trigger'),
    path('ambulances/', AmbulanceTelemetryView.as_view(), name='emergency-ambulances'),
    path('dispatches/', IncidentDispatchView.as_view(), name='emergency-dispatches'),
    path('dispatches/<int:dispatch_id>/', IncidentDispatchView.as_view(), name='emergency-dispatch-update'),
    path('blood-match/', EmergencyBloodMatchView.as_view(), name='emergency-blood-match'),
]
