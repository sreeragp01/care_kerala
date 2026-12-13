from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.utils import timezone
from apps.authentication.models import UserRole
from apps.patients.models import Patient
from apps.inventory.models import MedicineItem
from .cds_engine import ClinicalDecisionSupportEngine, ClinicalDecisionSupportLog, CDSReviewStatus, SAFETY_DISCLAIMER


class SpeechToTextView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        return Response({
            'transcript': "Patient reported mild knee joint stiffness. BP recorded at 130/85 mmHg, pulse 76 bpm. Pain managed satisfactorily with prescribed analgesics.",
            'disclaimer': SAFETY_DISCLAIMER,
            'status': 'success'
        })


class PatientSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id=None):
        user = request.user
        try:
            p_queryset = Patient.objects.all()
            if user.role not in [UserRole.SUPER_ADMIN, UserRole.ORG_ADMIN, UserRole.DOCTOR, UserRole.NURSE]:
                # Patients can only view their own summary
                p_queryset = p_queryset.filter(phone=user.phone)
            elif user.role != UserRole.SUPER_ADMIN and user.organization_id:
                p_queryset = p_queryset.filter(organization_id=user.organization_id)
            
            p = p_queryset.get(id=patient_id)
            tier_str = getattr(p, 'category_tier', 'Palliative Care')
            risk_str = getattr(p, 'risk_level', 'Stable')
            summary = f"AI Clinical Summary: Patient {p.name}, {p.age}y {p.gender}. Diagnosis: {getattr(p, 'diagnosis', '')}. Assigned tier: {tier_str}. Risk status: {risk_str}."
            return Response({
                'patient_id': patient_id, 
                'ai_summary': summary,
                'disclaimer': SAFETY_DISCLAIMER,
            })
        except Patient.DoesNotExist:
            return Response({'error': 'Patient record not found or access restricted.'}, status=404)


class NaturalQueryView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        query = request.data.get('query', '').lower()

        # Patient Privacy Enclosure
        if user.role in [UserRole.PATIENT, UserRole.FAMILY_MEMBER]:
            if any(k in query for k in ['critical', 'high risk', 'other patient', 'all patient', 'inventory', 'stock', 'ഗുരുതരം', 'സ്റ്റോക്ക്']):
                return Response({
                    'query': query,
                    'response': "🔒 Privacy Notice: Access to hospital-wide clinical triage and other patients' records is strictly restricted to authorized medical staff. As a patient, you can ask about your own appointments, medication schedule, or emergency ambulance support.",
                    'disclaimer': SAFETY_DISCLAIMER,
                })
            return Response({
                'query': query,
                'response': f"Hello {user.first_name or 'Patient'}! Your CareLink assistant is ready to help with your appointments, prescribed medication schedule, or emergency support.",
                'disclaimer': SAFETY_DISCLAIMER,
            })

        patients_qs = Patient.objects.all()
        medicines_qs = MedicineItem.objects.all()
        if user.role != UserRole.SUPER_ADMIN and user.organization_id:
            patients_qs = patients_qs.filter(organization_id=user.organization_id)
            medicines_qs = medicines_qs.filter(organization_id=user.organization_id)

        if 'critical' in query or 'high risk' in query:
            count = patients_qs.filter(risk_level='High Risk').count() if hasattr(Patient, 'risk_level') else 0
            msg = f"Found {count} High Risk critical patients in your organization needing urgent review."
        elif 'medicine' in query or 'stock' in query:
            count = medicines_qs.filter(stock_quantity__lte=20).count()
            msg = f"Found {count} medicines requiring re-order in your organization inventory."
        else:
            msg = f"Query '{query}' processed across organization records."

        return Response({
            'query': query, 
            'response': msg,
            'disclaimer': SAFETY_DISCLAIMER,
        })


class CDSEvaluationView(APIView):
    """Clinical Decision Support: Generates structured, deterministic-evaluated CDS recommendations."""
    permission_classes = [IsAuthenticated]

    def post(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({'error': 'Patient not found'}, status=404)

        symptoms = request.data.get('symptoms', '')
        cds_result = ClinicalDecisionSupportEngine.evaluate(patient=patient, symptoms=symptoms)
        return Response(cds_result, status=200)


class CDSPrescriptionSafetyView(APIView):
    """Evaluates candidate prescriptions for contraindications and drug interactions."""
    permission_classes = [IsAuthenticated]

    def post(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({'error': 'Patient not found'}, status=404)

        candidate_medications = request.data.get('medications', [])
        result = ClinicalDecisionSupportEngine.evaluate_prescription_safety(patient, candidate_medications)
        return Response(result, status=200)


class CDSMissedVisitRiskView(APIView):
    """Evaluates missed-visit / loss to follow-up risk."""
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({'error': 'Patient not found'}, status=404)

        result = ClinicalDecisionSupportEngine.predict_missed_visit_risk(patient)
        return Response(result, status=200)


class CDSLongitudinalSummaryView(APIView):
    """Synthesizes clinical history into structured handoff brief."""
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return Response({'error': 'Patient not found'}, status=404)

        result = ClinicalDecisionSupportEngine.generate_longitudinal_clinical_summary(patient)
        return Response(result, status=200)


class CDSClinicianReviewView(APIView):
    """Allows clinician to accept, override, or reject AI-assisted decision support recommendations."""
    permission_classes = [IsAuthenticated]

    def post(self, request, cds_log_id):
        try:
            log = ClinicalDecisionSupportLog.objects.get(id=cds_log_id)
        except ClinicalDecisionSupportLog.DoesNotExist:
            return Response({'error': 'CDS Log entry not found'}, status=404)

        status_input = request.data.get('status', 'ACCEPTED').upper()
        if status_input not in CDSReviewStatus.values:
            return Response({'error': f'Invalid status. Choices: {CDSReviewStatus.values}'}, status=400)

        action_taken = request.data.get('action_taken', '')
        override_reason = request.data.get('override_reason', '')

        # Enforce mandatory override reason on high risk / overridden alerts
        if status_input == CDSReviewStatus.OVERRIDDEN and not override_reason and not action_taken:
            return Response({
                'error': 'Mandatory clinical justification required when overriding clinical decision support recommendations.'
            }, status=status.HTTP_400_BAD_REQUEST)

        log.review_status = status_input
        log.reviewing_clinician = request.user
        log.clinician_action_taken = f"{action_taken} (Override reason: {override_reason})" if override_reason else action_taken
        log.reviewed_at = timezone.now()
        log.save()

        return Response({
            'cds_log_id': log.id,
            'review_status': log.review_status,
            'reviewing_clinician': request.user.username,
            'reviewed_at': log.reviewed_at.isoformat(),
            'action_taken': log.clinician_action_taken,
            'status': 'success'
        }, status=200)
