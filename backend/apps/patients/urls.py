from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import (
    PatientViewSet, CareTeamViewSet, CarePlanViewSet,
    CaregiverAccessViewSet, MedicationPlanViewSet
)
from .fhir_views import FHIRPatientExportView, FHIRBundleExportView
from .risk_timeline_views import PatientRiskTimelineView

router = DefaultRouter()
router.register(r'care-teams', CareTeamViewSet, basename='care-team')
router.register(r'care-plans', CarePlanViewSet, basename='care-plan')
router.register(r'caregivers', CaregiverAccessViewSet, basename='caregiver-access')
router.register(r'medications', MedicationPlanViewSet, basename='medication-plan')
router.register(r'', PatientViewSet, basename='patient')

urlpatterns = [
    path('<int:patient_id>/fhir/', FHIRBundleExportView.as_view(), name='patient-fhir-bundle'),
    path('<int:patient_id>/fhir/Patient/', FHIRPatientExportView.as_view(), name='patient-fhir-resource'),
    path('<int:patient_id>/risk-timeline/', PatientRiskTimelineView.as_view(), name='patient-risk-timeline'),
] + router.urls

