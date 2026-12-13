from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Q
from apps.patients.models import (
    Patient, Prescription,
    ClinicalEncounter, EncounterType, EncounterStatus,
    ProblemList, ProblemSeverity, ClinicalStatus,
    MedicationAdministrationRecord, MedicationRoute,
    ClinicalReferral, ReferralUrgency, ReferralStatus
)
from apps.organizations.models import Organization
from apps.authentication.models import UserRole
from apps.authentication.authorization_service import AuthorizationService, Action, ReasonCode
from apps.authentication.permissions import CanPerformAction

class ClinicalEncounterListView(APIView):
    """
    Lists clinical encounters for a patient or organization.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('clinical.read')]

    def get(self, request):
        user = request.user
        org = user.organization
        patient_id = request.query_params.get('patient_id')

        qs = ClinicalEncounter.objects.all()
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        if user.role != UserRole.SUPER_ADMIN and org:
            qs = qs.filter(organization=org)

        encounters = [
            {
                "id": e.id,
                "patient_id": e.patient_id,
                "patient_name": e.patient.name,
                "clinician_id": e.clinician_id,
                "clinician_username": e.clinician.username if e.clinician else None,
                "encounter_type": e.encounter_type,
                "encounter_status": e.encounter_status,
                "chief_complaint": e.chief_complaint,
                "clinical_assessment_notes": e.clinical_assessment_notes,
                "treatment_administered": e.treatment_administered,
                "vitals_summary": e.vitals_summary,
                "start_time": e.start_time.isoformat() if e.start_time else None,
                "end_time": e.end_time.isoformat() if e.end_time else None,
            }
            for e in qs.select_related('patient', 'clinician')[:100]
        ]
        return Response({"encounters": encounters, "count": len(encounters)}, status=status.HTTP_200_OK)


class ClinicalEncounterCreateView(APIView):
    """
    Creates and initiates a new clinical encounter.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('clinical.write')]

    def post(self, request):
        user = request.user
        patient_id = request.data.get('patient_id')
        if not patient_id:
            return Response({"error": "patient_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)

        # Cross-tenant check
        if user.organization_id and patient.organization_id != user.organization_id and user.role != UserRole.SUPER_ADMIN:
            return Response({
                "error": "Cross-tenant access violation: Cannot conduct encounter for patient in another organization.",
                "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT
            }, status=status.HTTP_403_FORBIDDEN)

        encounter_type = request.data.get('encounter_type', EncounterType.HOME_VISIT)
        chief_complaint = request.data.get('chief_complaint', '')
        notes = request.data.get('clinical_assessment_notes', '')
        treatment = request.data.get('treatment_administered', '')
        vitals = request.data.get('vitals_summary', {})

        encounter = ClinicalEncounter.objects.create(
            patient=patient,
            organization=patient.organization,
            clinician=user,
            encounter_type=encounter_type,
            encounter_status=EncounterStatus.IN_PROGRESS,
            chief_complaint=chief_complaint,
            clinical_assessment_notes=notes,
            treatment_administered=treatment,
            vitals_summary=vitals
        )

        return Response({
            "message": f"Clinical encounter #{encounter.id} initiated for {patient.name}.",
            "encounter_id": encounter.id,
            "encounter_type": encounter.encounter_type,
            "status": encounter.encounter_status
        }, status=status.HTTP_201_CREATED)


class ClinicalEncounterCompleteView(APIView):
    """
    Finalizes and closes a clinical encounter.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('clinical.write')]

    def post(self, request, encounter_id):
        user = request.user
        encounter = get_object_or_404(ClinicalEncounter, pk=encounter_id)

        if user.organization_id and encounter.organization_id != user.organization_id and user.role != UserRole.SUPER_ADMIN:
            return Response({
                "error": "Cross-tenant access violation.",
                "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT
            }, status=status.HTTP_403_FORBIDDEN)

        encounter.encounter_status = EncounterStatus.COMPLETED
        encounter.end_time = timezone.now()
        encounter.clinical_assessment_notes = request.data.get('clinical_assessment_notes', encounter.clinical_assessment_notes)
        encounter.treatment_administered = request.data.get('treatment_administered', encounter.treatment_administered)
        encounter.follow_up_recommendation = request.data.get('follow_up_recommendation', encounter.follow_up_recommendation)
        encounter.save()

        return Response({
            "message": f"Encounter #{encounter.id} marked as COMPLETED.",
            "encounter_id": encounter.id,
            "status": encounter.encounter_status,
            "end_time": encounter.end_time.isoformat()
        }, status=status.HTTP_200_OK)


class ProblemListView(APIView):
    """
    Longitudinal problem list and formal clinical diagnoses.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('clinical.read')]

    def get(self, request):
        patient_id = request.query_params.get('patient_id')
        if not patient_id:
            return Response({"error": "patient_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        problems = ProblemList.objects.filter(patient=patient)

        problems_data = [
            {
                "id": p.id,
                "icd10_code": p.icd10_code,
                "condition_name": p.condition_name,
                "severity": p.severity,
                "clinical_status": p.clinical_status,
                "diagnosed_by": p.diagnosed_by_doctor.username if p.diagnosed_by_doctor else None,
                "diagnosed_at": p.diagnosed_at.isoformat(),
            }
            for p in problems
        ]
        return Response({"problems": problems_data, "count": len(problems_data)}, status=status.HTTP_200_OK)

    def post(self, request):
        user = request.user
        # Doctor only can add formal diagnoses
        if user.role != UserRole.DOCTOR:
            return Response({
                "error": "Clinical authority violation: Only registered medical doctors can add diagnoses.",
                "reason_code": ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY
            }, status=status.HTTP_403_FORBIDDEN)

        patient_id = request.data.get('patient_id')
        condition_name = request.data.get('condition_name')
        icd10_code = request.data.get('icd10_code', 'R69')
        severity = request.data.get('severity', ProblemSeverity.MODERATE)
        clinical_status = request.data.get('clinical_status', ClinicalStatus.ACTIVE)

        if not patient_id or not condition_name:
            return Response({"error": "patient_id and condition_name are required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        problem = ProblemList.objects.create(
            patient=patient,
            organization=patient.organization,
            diagnosed_by_doctor=user,
            condition_name=condition_name,
            icd10_code=icd10_code,
            severity=severity,
            clinical_status=clinical_status,
            notes=request.data.get('notes', '')
        )

        return Response({
            "message": f"Diagnosis '{problem.condition_name}' added to problem list.",
            "problem_id": problem.id,
            "icd10_code": problem.icd10_code,
            "clinical_status": problem.clinical_status
        }, status=status.HTTP_201_CREATED)


class MedicationAdministrationView(APIView):
    """
    Records nurse medication administration (MAR) during palliative visits.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        patient_id = request.query_params.get('patient_id')
        if not patient_id:
            return Response({"error": "patient_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        records = MedicationAdministrationRecord.objects.filter(patient=patient)

        records_data = [
            {
                "id": r.id,
                "medication_name": r.medication_name,
                "dose_administered": r.dose_administered,
                "route": r.route,
                "administered_by": r.administered_by_nurse.username if r.administered_by_nurse else None,
                "administered_at": r.administered_at.isoformat(),
                "adverse_reaction_noted": r.adverse_reaction_noted,
            }
            for r in records
        ]
        return Response({"administrations": records_data, "count": len(records_data)}, status=status.HTTP_200_OK)

    def post(self, request):
        user = request.user
        if user.role not in [UserRole.NURSE, UserRole.DOCTOR]:
            return Response({
                "error": "Clinical authority violation: Only nurses and doctors can administer medications.",
                "reason_code": ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY
            }, status=status.HTTP_403_FORBIDDEN)

        patient_id = request.data.get('patient_id')
        medication_name = request.data.get('medication_name')
        dose = request.data.get('dose_administered')
        route = request.data.get('route', MedicationRoute.ORAL)
        prescription_id = request.data.get('prescription_id')

        if not patient_id or not medication_name or not dose:
            return Response({"error": "patient_id, medication_name, and dose_administered are required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        prescription = Prescription.objects.filter(pk=prescription_id).first() if prescription_id else None

        mar = MedicationAdministrationRecord.objects.create(
            patient=patient,
            organization=patient.organization,
            prescription=prescription,
            administered_by_nurse=user,
            medication_name=medication_name,
            dose_administered=dose,
            route=route,
            adverse_reaction_noted=request.data.get('adverse_reaction_noted', '')
        )

        return Response({
            "message": f"Administration of {mar.medication_name} ({mar.dose_administered}) recorded.",
            "mar_id": mar.id,
            "administered_at": mar.administered_at.isoformat()
        }, status=status.HTTP_201_CREATED)


class ClinicalReferralView(APIView):
    """
    Creates and lists inter-facility clinical referrals.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        org = user.organization
        qs = ClinicalReferral.objects.all()

        if user.role != UserRole.SUPER_ADMIN and org:
            qs = qs.filter(Q(from_organization=org) | Q(to_organization=org))

        referrals_data = [
            {
                "id": ref.id,
                "patient_id": ref.patient_id,
                "patient_name": ref.patient.name,
                "from_organization": ref.from_organization.name,
                "to_organization": ref.to_organization.name,
                "referring_doctor": ref.referring_doctor.username if ref.referring_doctor else None,
                "specialty": ref.specialty,
                "urgency": ref.urgency,
                "clinical_summary": ref.clinical_summary,
                "referral_status": ref.referral_status,
                "created_at": ref.created_at.isoformat(),
            }
            for ref in qs.select_related('patient', 'from_organization', 'to_organization', 'referring_doctor')[:100]
        ]
        return Response({"referrals": referrals_data, "count": len(referrals_data)}, status=status.HTTP_200_OK)

    def post(self, request):
        user = request.user
        if user.role != UserRole.DOCTOR:
            return Response({
                "error": "Clinical authority violation: Only doctors can issue clinical referrals.",
                "reason_code": ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY
            }, status=status.HTTP_403_FORBIDDEN)

        patient_id = request.data.get('patient_id')
        to_org_id = request.data.get('to_organization_id')
        specialty = request.data.get('specialty', 'Palliative Oncology')
        urgency = request.data.get('urgency', ReferralUrgency.ROUTINE)
        summary = request.data.get('clinical_summary', '')

        if not patient_id or not to_org_id or not summary:
            return Response({"error": "patient_id, to_organization_id, and clinical_summary are required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        to_org = get_object_or_404(Organization, pk=to_org_id)

        referral = ClinicalReferral.objects.create(
            patient=patient,
            from_organization=patient.organization,
            to_organization=to_org,
            referring_doctor=user,
            specialty=specialty,
            urgency=urgency,
            clinical_summary=summary,
            referral_status=ReferralStatus.PENDING
        )

        return Response({
            "message": f"Referral #{referral.id} created to {to_org.name}.",
            "referral_id": referral.id,
            "status": referral.referral_status
        }, status=status.HTTP_201_CREATED)
