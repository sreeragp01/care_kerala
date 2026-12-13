"""
CareLink Kerala — Purpose-Based Consent & Fine-Grained Access Engine (ABAC/CBAC)
Enforces: Role + Patient Consent + Purpose -> Data Permission
"""
from typing import Dict, Any, List, Tuple
from django.utils import timezone
from apps.authentication.models import UserRole
from apps.patients.models import Patient, PatientConsent, PatientDataScope, ConsentPurpose, ConsentStatus, PatientAuditLog


class ConsentAccessEvaluator:
    """
    Evaluates whether a user with a specific role and declared purpose has 
    explicit or implied consent to access specific data scopes of a patient record.
    """

    # Role baseline default scopes when operating under legitimate institutional purpose
    ROLE_DEFAULT_SCOPES = {
        UserRole.SUPER_ADMIN: [PatientDataScope.FULL_CLINICAL],
        UserRole.ORG_ADMIN: [PatientDataScope.FULL_CLINICAL],
        UserRole.DOCTOR: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
            PatientDataScope.CLINICAL_VITALS,
            PatientDataScope.MEDICAL_HISTORY,
            PatientDataScope.MEDICATION_PLAN,
            PatientDataScope.FULL_CLINICAL,
        ],
        UserRole.NURSE: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
            PatientDataScope.CLINICAL_VITALS,
            PatientDataScope.MEDICAL_HISTORY,
            PatientDataScope.MEDICATION_PLAN,
        ],
        UserRole.MODERATOR: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
            PatientDataScope.CLINICAL_VITALS,
        ],
        UserRole.RECEPTION: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
        ],
        UserRole.VOLUNTEER: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
        ],
        UserRole.BLOOD_DONOR: [
            # Donors can NEVER view identifiable clinical or contact details directly
        ],
        UserRole.PATIENT: [
            PatientDataScope.FULL_CLINICAL,
        ],
        UserRole.FAMILY_MEMBER: [
            PatientDataScope.DEMOGRAPHICS,
            PatientDataScope.LOCATION_CONTACT,
            PatientDataScope.CLINICAL_VITALS,
        ],
    }


    @classmethod
    def evaluate(
        cls, 
        user: Any, 
        patient: Patient, 
        purpose: str = ConsentPurpose.DIRECT_TREATMENT, 
        requested_scope: str = None
    ) -> Tuple[bool, str, List[str]]:
        """
        Returns (is_allowed, rationale_message, list_of_active_allowed_scopes)
        """
        user_role = getattr(user, 'role', UserRole.PATIENT)

        # 1. SuperAdmin / Institutional Admin bypass under administrative governance
        if user_role in [UserRole.SUPER_ADMIN, UserRole.ORG_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.ORGANIZATION_OWNER]:
            return True, "Authorized via Institutional Governance Role", [PatientDataScope.FULL_CLINICAL]

        # 2. Patient requesting their own record
        if user_role in [UserRole.PATIENT]:
            if getattr(user, 'phone', '') == patient.phone:
                return True, "Authorized self-access by patient", [PatientDataScope.FULL_CLINICAL]

        # 3. Emergency Break-Glass Workflow (Ambulance / SOS Resuscitation)
        if purpose == ConsentPurpose.EMERGENCY_CARE:
            emergency_scopes = [
                PatientDataScope.DEMOGRAPHICS, 
                PatientDataScope.LOCATION_CONTACT, 
                PatientDataScope.CLINICAL_VITALS, 
                PatientDataScope.MEDICAL_HISTORY
            ]
            # Log emergency break-glass audit entry
            PatientAuditLog.objects.create(
                patient=patient,
                user_username=getattr(user, 'username', 'emergency_operator'),
                user_role=user_role,
                organization_name=getattr(patient.organization, 'name', ''),
                action='EMERGENCY_BREAK_GLASS_ACCESS',
                details=f"Emergency break-glass access invoked by {user.username} for purpose: {purpose}"
            )
            return True, "Authorized under Emergency Break-Glass Protocol", emergency_scopes

        # 3.5 Check for explicit Revocation
        revoked_consents = PatientConsent.objects.filter(
            patient=patient,
            status=ConsentStatus.REVOKED
        )
        for r_consent in revoked_consents:
            if (r_consent.granted_to_user and r_consent.granted_to_user.id == user.id) or (r_consent.granted_to_role and r_consent.granted_to_role == user_role):
                return False, f"Access Denied: Patient has explicitly revoked consent for this user/role: {r_consent.revocation_reason or 'Consent withdrawn'}", []

        # 4. Check for explicit PatientConsent records
        explicit_consents = PatientConsent.objects.filter(
            patient=patient,
            status=ConsentStatus.ACTIVE
        )

        # Match specific user consent or role-wide consent
        active_scopes = set()
        matched_explicit = False

        for consent in explicit_consents:
            if consent.valid_until and timezone.now() > consent.valid_until:
                continue
            
            # Check user match or role match
            user_matches = consent.granted_to_user and consent.granted_to_user.id == user.id
            role_matches = consent.granted_to_role and consent.granted_to_role == user_role
            purpose_matches = not consent.purpose or consent.purpose == purpose

            if (user_matches or role_matches) and purpose_matches:
                matched_explicit = True
                active_scopes.update(consent.allowed_scopes)

        if matched_explicit:
            if PatientDataScope.FULL_CLINICAL in active_scopes:
                allowed = True
            elif requested_scope:
                allowed = (requested_scope in active_scopes)
            else:
                allowed = len(active_scopes) > 0
            
            return allowed, "Authorized via Active Patient Consent Grant", list(active_scopes)

        # 5. Role-based fallback within authorized clinical care context
        role_scopes = cls.ROLE_DEFAULT_SCOPES.get(user_role, [])
        if user_role in [UserRole.DOCTOR, UserRole.NURSE, UserRole.MODERATOR]:
            # Same organization clinical team implied consent for treatment
            if user.organization_id == patient.organization_id:
                if requested_scope:
                    allowed = (requested_scope in role_scopes) or (PatientDataScope.FULL_CLINICAL in role_scopes)
                else:
                    allowed = len(role_scopes) > 0
                return allowed, "Authorized via Institutional Care Team Role", role_scopes


        if user_role == UserRole.VOLUNTEER:
            volunteer_scopes = [PatientDataScope.DEMOGRAPHICS, PatientDataScope.LOCATION_CONTACT]
            if requested_scope and requested_scope not in volunteer_scopes:
                return False, "Access Denied: Volunteers are strictly restricted from clinical and vitals records", []
            return True, "Authorized for Volunteer Logistics & Transport Only", volunteer_scopes

        # 6. Default Deny
        return False, "Access Denied: No active consent or authorized clinical purpose found for this scope", []

    @classmethod
    def sanitize_payload(cls, patient_data: Dict[str, Any], allowed_scopes: List[str]) -> Dict[str, Any]:
        """
        Dynamically redacts/sanitizes fields from patient dictionaries based on allowed scopes.
        """
        if PatientDataScope.FULL_CLINICAL in allowed_scopes:
            return patient_data

        sanitized = dict(patient_data)

        # Clinical History / Diagnosis redaction
        if PatientDataScope.MEDICAL_HISTORY not in allowed_scopes:
            sanitized['diagnosis'] = '[REDACTED - SENSITIVE CLINICAL DATA]'
            sanitized['ai_summary'] = '[REDACTED]'
            sanitized['risk_level'] = '[REDACTED]'
            sanitized['care_plan'] = None
            sanitized['care_goals'] = []

        # Clinical Vitals redaction
        if PatientDataScope.CLINICAL_VITALS not in allowed_scopes:
            sanitized['vitals_history'] = []
            sanitized['latest_vitals'] = None

        # Location & Contact redaction
        if PatientDataScope.LOCATION_CONTACT not in allowed_scopes:
            sanitized['phone'] = '[REDACTED]'
            sanitized['address'] = '[REDACTED]'
            sanitized['emergency_contact_name'] = '[REDACTED]'
            sanitized['emergency_contact_phone'] = '[REDACTED]'

        # Medication redaction
        if PatientDataScope.MEDICATION_PLAN not in allowed_scopes:
            sanitized['medication_plans'] = []

        return sanitized
