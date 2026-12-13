from django.urls import path
from .prescription_views import (
    PrescriptionListView,
    PrescriptionCreateView,
    PrescriptionSignView,
    PrescriptionDispenseView,
)

urlpatterns = [
    path('', PrescriptionListView.as_view(), name='prescription-list'),
    path('create/', PrescriptionCreateView.as_view(), name='prescription-create'),
    path('<int:prescription_id>/sign/', PrescriptionSignView.as_view(), name='prescription-sign'),
    path('<int:prescription_id>/dispense/', PrescriptionDispenseView.as_view(), name='prescription-dispense'),
]
