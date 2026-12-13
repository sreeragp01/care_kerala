"""
CareLink Kerala — FHIR R4 & ABDM API Views
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from apps.patients.models import Patient
from apps.patients.fhir_adapters import (
    FHIRPatientAdapter, 
    FHIRObservationAdapter, 
    FHIRMedicationStatementAdapter, 
    FHIRBundleBuilder
)
from apps.patients.consent_engine import ConsentAccessEvaluator
from apps.patients.models import PatientDataScope, ConsentPurpose


class FHIRPatientExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({"error": "Patient resource not found"}, status=status.HTTP_404_NOT_FOUND)

        # Evaluate Consent & Purpose
        purpose = request.query_params.get('purpose', ConsentPurpose.DIRECT_TREATMENT)
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=request.user,
            patient=patient,
            purpose=purpose,
            requested_scope=PatientDataScope.DEMOGRAPHICS
        )

        if not allowed:
            return Response({"error": f"FHIR Access Denied: {reason}"}, status=status.HTTP_403_FORBIDDEN)

        fhir_data = FHIRPatientAdapter.to_fhir(patient)
        return Response(fhir_data, status=status.HTTP_200_OK, content_type="application/fhir+json")


class FHIRBundleExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({"error": "Patient resource not found"}, status=status.HTTP_404_NOT_FOUND)

        purpose = request.query_params.get('purpose', ConsentPurpose.DIRECT_TREATMENT)
        allowed, reason, scopes = ConsentAccessEvaluator.evaluate(
            user=request.user,
            patient=patient,
            purpose=purpose,
            requested_scope=PatientDataScope.FULL_CLINICAL
        )

        if not allowed:
            return Response({"error": f"FHIR Bundle Export Denied: {reason}"}, status=status.HTTP_403_FORBIDDEN)

        bundle = FHIRBundleBuilder.build_patient_record_bundle(patient)
        return Response(bundle, status=status.HTTP_200_OK, content_type="application/fhir+json")
