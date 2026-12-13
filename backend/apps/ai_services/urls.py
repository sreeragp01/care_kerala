from django.urls import path
from .views import (
    SpeechToTextView, PatientSummaryView, NaturalQueryView,
    CDSEvaluationView, CDSPrescriptionSafetyView,
    CDSMissedVisitRiskView, CDSLongitudinalSummaryView,
    CDSClinicianReviewView
)

urlpatterns = [
    path('speech-to-text/', SpeechToTextView.as_view(), name='ai_speech_to_text'),
    path('patient-summary/<int:patient_id>/', PatientSummaryView.as_view(), name='ai_patient_summary'),
    path('natural-query/', NaturalQueryView.as_view(), name='ai_natural_query'),
    path('cds/evaluate/<int:patient_id>/', CDSEvaluationView.as_view(), name='ai_cds_evaluate'),
    path('cds/prescription-safety/<int:patient_id>/', CDSPrescriptionSafetyView.as_view(), name='ai_cds_prescription_safety'),
    path('cds/missed-visit-risk/<int:patient_id>/', CDSMissedVisitRiskView.as_view(), name='ai_cds_missed_visit_risk'),
    path('cds/longitudinal-summary/<int:patient_id>/', CDSLongitudinalSummaryView.as_view(), name='ai_cds_longitudinal_summary'),
    path('cds/review/<int:cds_log_id>/', CDSClinicianReviewView.as_view(), name='ai_cds_review'),
]
