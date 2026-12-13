from django.urls import path
from .clinical_workflow_views import (
    ClinicalEncounterListView,
    ClinicalEncounterCreateView,
    ClinicalEncounterCompleteView,
    ProblemListView,
    MedicationAdministrationView,
    ClinicalReferralView
)

urlpatterns = [
    path('encounters/', ClinicalEncounterListView.as_view(), name='clinical-encounters-list'),
    path('encounters/create/', ClinicalEncounterCreateView.as_view(), name='clinical-encounters-create'),
    path('encounters/<int:encounter_id>/complete/', ClinicalEncounterCompleteView.as_view(), name='clinical-encounters-complete'),
    path('problems/', ProblemListView.as_view(), name='clinical-problems'),
    path('medications/administer/', MedicationAdministrationView.as_view(), name='clinical-medication-administer'),
    path('referrals/', ClinicalReferralView.as_view(), name='clinical-referrals'),
]
