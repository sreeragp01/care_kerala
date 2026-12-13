import hashlib
import json
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.patients.models import Patient, Prescription, PrescriptionStatus
from apps.patients.care_task_engine import CareTaskEngine
from apps.authentication.models import User, UserRole, DenialSeverity, AuthorizationDenialAudit
from apps.authentication.authorization_service import AuthorizationService, Action, ReasonCode
from apps.authentication.permissions import CanPerformAction

class PrescriptionListView(APIView):
    """
    Lists prescriptions for a patient or organization.
    Clinical read access required.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('clinical.read')]

    def get(self, request):
        user = request.user
        org = user.organization

        patient_id = request.query_params.get('patient_id')
        qs = Prescription.objects.all()

        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        if user.role != UserRole.SUPER_ADMIN and org:
            qs = qs.filter(organization=org)

        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)

        rx_data = [
            {
                "id": rx.id,
                "patient_id": rx.patient_id,
                "patient_name": rx.patient.name,
                "doctor_id": rx.doctor_id,
                "doctor_username": rx.doctor.username if rx.doctor else None,
                "medications": rx.medications,
                "clinical_indication": rx.clinical_indication,
                "is_signed": rx.is_signed,
                "signed_at": rx.signed_at.isoformat() if rx.signed_at else None,
                "signer_medical_reg_no": rx.signer_medical_reg_no,
                "signed_payload_digest": rx.signed_payload_digest,
                "status": rx.status,
                "dispensed_by": rx.dispensed_by_pharmacist.username if rx.dispensed_by_pharmacist else None,
                "dispensed_at": rx.dispensed_at.isoformat() if rx.dispensed_at else None,
                "created_at": rx.created_at.isoformat() if rx.created_at else None,
            }
            for rx in qs.select_related('patient', 'doctor', 'dispensed_by_pharmacist')[:100]
        ]

        return Response({"prescriptions": rx_data, "count": len(rx_data)}, status=status.HTTP_200_OK)


class PrescriptionCreateView(APIView):
    """
    Creates a new draft/active prescription.
    Strict Clinical Authority Boundary: Only DOCTOR can create prescriptions.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user

        # Strict Clinical Authority Verification
        decision = AuthorizationService.evaluate(
            user=user,
            action=Action.PRESCRIPTION_CREATE
        )
        if not decision.is_allowed:
            return Response({
                "error": "Clinical authority violation: Only registered medical doctors can create prescriptions.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        patient_id = request.data.get('patient_id')
        if not patient_id:
            return Response({"error": "patient_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)
        medications = request.data.get('medications', [])
        clinical_indication = request.data.get('clinical_indication', '')
        cds_alerts_acknowledged = request.data.get('cds_alerts_acknowledged', [])
        cds_override_reason = request.data.get('cds_override_reason', '')

        if not medications:
            return Response({"error": "At least one medication item is required."}, status=status.HTTP_400_BAD_REQUEST)

        rx = Prescription.objects.create(
            patient=patient,
            organization=patient.organization,
            doctor=user,
            medications=medications,
            clinical_indication=clinical_indication,
            cds_alerts_acknowledged=cds_alerts_acknowledged,
            cds_override_reason=cds_override_reason,
            status=PrescriptionStatus.DRAFT
        )

        return Response({
            "message": f"Prescription #{rx.id} created as DRAFT for patient {patient.name}.",
            "prescription_id": rx.id,
            "patient_id": patient.id,
            "status": rx.status,
            "is_signed": rx.is_signed,
        }, status=status.HTTP_201_CREATED)


class PrescriptionSignView(APIView):
    """
    Cryptographically signs a prescription with doctor credentials and digital seal.
    Strict Clinical Authority: Only DOCTOR role with medical_council_reg_no can sign.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, prescription_id):
        user = request.user
        rx = get_object_or_404(Prescription, pk=prescription_id)

        # 1. Authorize Prescription Signing
        decision = AuthorizationService.evaluate(
            user=user,
            action=Action.PRESCRIPTION_SIGN,
            resource=rx
        )
        if not decision.is_allowed:
            return Response({
                "error": "Clinical authority violation: Non-doctor role cannot sign clinical prescriptions.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        # 2. Verify Doctor Credentials
        reg_no = getattr(user, 'medical_council_reg_no', '')
        if not reg_no:
            return Response({
                "error": "Medical council registration number is required on doctor profile to sign prescriptions.",
                "reason_code": "AUTH_DENIED_MISSING_MEDICAL_CREDENTIALS"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 3. Construct Canonical Signing Payload
        canonical_dict = {
            "prescription_id": rx.id,
            "patient_id": rx.patient_id,
            "patient_code": rx.patient.patient_id_code,
            "doctor_username": user.username,
            "signer_medical_reg_no": reg_no,
            "medications": rx.medications,
            "clinical_indication": rx.clinical_indication,
            "signing_timestamp": timezone.now().isoformat()
        }
        canonical_str = json.dumps(canonical_dict, sort_keys=True)
        digest = hashlib.sha256(canonical_str.encode('utf-8')).hexdigest()

        # Simulated Cryptographic Signature (ECDSA-SHA256 placeholder)
        simulated_sig = hashlib.sha256(f"{digest}|{reg_no}|CARELINK_KERALA_KEY".encode('utf-8')).hexdigest()

        rx.is_signed = True
        rx.signed_at = timezone.now()
        rx.signer_medical_reg_no = reg_no
        rx.signed_payload_digest = digest
        rx.signature_bytes = simulated_sig
        rx.status = PrescriptionStatus.ACTIVE
        rx.save()

        # 4. Trigger Pharmacy Dispensing CareTask
        med_summary = ", ".join([f"{m.get('name', 'Drug')} {m.get('dosage', '')}" for m in rx.medications])
        CareTaskEngine.trigger_prescription_task(
            patient=rx.patient,
            prescription_id=rx.id,
            medication_summary=med_summary,
            created_by=user
        )

        return Response({
            "message": f"Prescription #{rx.id} successfully cryptographically signed by Dr. {user.username} ({reg_no}).",
            "prescription_id": rx.id,
            "is_signed": True,
            "signer_medical_reg_no": reg_no,
            "signed_payload_digest": digest,
            "status": rx.status,
            "signed_at": rx.signed_at.isoformat(),
        }, status=status.HTTP_200_OK)


class PrescriptionDispenseView(APIView):
    """
    Dispenses an active/signed prescription at the pharmacy.
    Strict Clinical Authority: Only PHARMACIST or DOCTOR role can dispense.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, prescription_id):
        user = request.user
        rx = get_object_or_404(Prescription, pk=prescription_id)

        # 1. Authorize Dispensing
        decision = AuthorizationService.evaluate(
            user=user,
            action=Action.PRESCRIPTION_DISPENSE,
            resource=rx
        )
        if not decision.is_allowed:
            return Response({
                "error": "Clinical authority violation: Only pharmacist can dispense prescriptions.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        # 2. Prescription must be signed
        if not rx.is_signed:
            return Response({
                "error": "Cannot dispense an unsigned draft prescription. Doctor signature required.",
                "reason_code": "CLINICAL_DISPENSE_UNSIGNED_PRESCRIPTION"
            }, status=status.HTTP_400_BAD_REQUEST)

        dispense_notes = request.data.get('dispense_notes', 'Medication dispensed according to clinical prescription.')

        rx.status = PrescriptionStatus.DISPENSED
        rx.dispensed_by_pharmacist = user
        rx.dispensed_at = timezone.now()
        rx.dispense_notes = dispense_notes
        rx.save()

        return Response({
            "message": f"Prescription #{rx.id} successfully dispensed by {user.username}.",
            "prescription_id": rx.id,
            "status": rx.status,
            "dispensed_by": user.username,
            "dispensed_at": rx.dispensed_at.isoformat(),
            "dispense_notes": rx.dispense_notes,
        }, status=status.HTTP_200_OK)
