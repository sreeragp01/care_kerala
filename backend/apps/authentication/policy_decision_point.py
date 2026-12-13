from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Set
from django.utils import timezone
from apps.authentication.models import User, UserRole, DenialSeverity, ServicePrincipal, ExternalActor, ServicePrincipalToken
from apps.authentication.authorization_service import Action, ReasonCode, AuthorizationDecision

class PurposeCode:
    DIRECT_CARE = 'DIRECT_CARE'
    CARE_COORDINATION = 'CARE_COORDINATION'
    PUBLIC_HEALTH_REPORTING = 'PUBLIC_HEALTH_REPORTING'
    COMPLIANCE_AUDIT = 'COMPLIANCE_AUDIT'
    EMERGENCY_OVERRIDE = 'EMERGENCY_OVERRIDE'
    ADMINISTRATIVE_MANAGEMENT = 'ADMINISTRATIVE_MANAGEMENT'


class ConsentScope:
    FULL_RECORD = 'FULL_RECORD'
    CLINICAL_SUMMARY = 'CLINICAL_SUMMARY'
    VITALS_ONLY = 'VITALS_ONLY'
    MEDICATION_HISTORY = 'MEDICATION_HISTORY'
    FAMILY_DISCLOSURE = 'FAMILY_DISCLOSURE'
    RESTRICTED = 'RESTRICTED'


class PolicyDecisionPoint:
    """
    Advanced Healthcare ABAC Policy Decision Point (PDP) for CareLink Kerala.
    Evaluates:
      Subject (User, Role, Suspension, Tenant)
      + Object (Resource, Classification, Owner Tenant)
      + Action (Read, Write, Sign, Dispense, Revoke)
      + Context (Purpose, Consent Scope, CareTeam Relationship, BreakGlass State, IP, Timestamp)
    """

    POLICY_VERSION = "CareLink-ABAC-PDP-v3.0-KeralaHealth"

    @classmethod
    def evaluate_request(
        cls,
        user: Optional[User],
        action: str,
        resource: Optional[Any] = None,
        purpose: str = PurposeCode.DIRECT_CARE,
        requested_scope: str = ConsentScope.FULL_RECORD,
        is_break_glass: bool = False,
        context: Optional[Dict[str, Any]] = None
    ) -> AuthorizationDecision:
        context = context or {}
        now = timezone.now()

        # 1. Subject Identification & Base Validation
        if not user or not getattr(user, 'is_authenticated', False):
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_UNAUTHENTICATED,
                reason_detail="Unauthenticated subject",
                severity=DenialSeverity.LOW,
                user=user, action=action, resource=resource, purpose=purpose
            )

        if not getattr(user, 'is_active', True) or getattr(user, 'is_suspended', False):
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_USER_SUSPENDED,
                reason_detail=f"Subject account '{user.username}' is suspended or deactivated",
                severity=DenialSeverity.MEDIUM,
                user=user, action=action, resource=resource, purpose=purpose
            )

        role = getattr(user, 'role', None)
        if not role:
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_NO_ROLE,
                reason_detail="Subject has no assigned governance role",
                severity=DenialSeverity.LOW,
                user=user, action=action, resource=resource, purpose=purpose
            )

        # 2. Organization Tenant Operational State
        user_org = getattr(user, 'organization', None)
        if user_org and role not in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]:
            if not user_org.is_operational():
                return cls._denial(
                    reason_code=ReasonCode.AUTH_DENIED_ORG_NON_OPERATIONAL,
                    reason_detail=f"Tenant organization '{user_org.name}' is non-operational (Status: {user_org.status})",
                    severity=DenialSeverity.MEDIUM,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        # 3. Privilege Escalation Barrier (CRITICAL)
        if action in [Action.USER_UPDATE_ROLE, Action.USER_CREATE, Action.USER_INVITE]:
            target_role = context.get('target_role')
            if target_role in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]:
                if role != UserRole.SUPER_ADMIN:
                    return cls._denial(
                        reason_code=ReasonCode.AUTH_DENIED_PRIVILEGE_ESCALATION,
                        reason_detail=f"Privilege escalation defense: Role '{role}' cannot assign platform role '{target_role}'",
                        severity=DenialSeverity.CRITICAL,
                        user=user, action=action, resource=resource, purpose=purpose
                    )

        # 4. Strict Clinical Authority Boundary (CRITICAL)
        if action in [Action.PRESCRIPTION_SIGN, Action.CLINICAL_WRITE]:
            if role != UserRole.DOCTOR:
                return cls._denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail=f"Clinical safety boundary: Non-doctor role '{role}' cannot perform clinical write or prescription signing",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        if action == Action.PRESCRIPTION_DISPENSE:
            if role not in [UserRole.PHARMACIST, UserRole.DOCTOR]:
                return cls._denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail=f"Clinical safety boundary: Non-pharmacist role '{role}' cannot dispense pharmaceuticals",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        # 5. Volunteer Redaction Barrier (HIGH)
        if role == UserRole.VOLUNTEER:
            if action in [Action.CLINICAL_READ, Action.CLINICAL_WRITE, Action.VITAL_READ, Action.VITAL_RECORD]:
                return cls._denial(
                    reason_code=ReasonCode.AUTH_DENIED_VOLUNTEER_BARRIER,
                    reason_detail="Volunteers are strictly blocked from accessing patient clinical and vitals records",
                    severity=DenialSeverity.HIGH,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        # 6. SuperAdmin Clinical Redaction (CRITICAL)
        if role == UserRole.SUPER_ADMIN and action in [Action.CLINICAL_READ, Action.CLINICAL_WRITE, Action.VITAL_READ, Action.VITAL_RECORD]:
            if not is_break_glass:
                return cls._denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail="SuperAdmin is barred from direct PHI clinical records without an approved emergency break-glass audit trail",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        # 7. Purpose-Based Access Verification
        valid_purposes_for_role = cls._get_valid_purposes_for_role(role)
        if purpose not in valid_purposes_for_role and not is_break_glass:
            return cls._denial(
                reason_code="AUTH_DENIED_INVALID_PURPOSE",
                reason_detail=f"Purpose '{purpose}' is invalid or unauthorized for role '{role}'",
                severity=DenialSeverity.HIGH,
                user=user, action=action, resource=resource, purpose=purpose
            )

        # 8. Tenant Boundary & Care Team Relationship (HIGH)
        if resource and role != UserRole.SUPER_ADMIN:
            target_org_id = cls._extract_resource_org_id(resource)
            if target_org_id and user.organization_id and target_org_id != user.organization_id:
                if not is_break_glass:
                    return cls._denial(
                        reason_code=ReasonCode.AUTH_DENIED_CROSS_TENANT,
                        reason_detail=f"Cross-tenant isolation violation: User belongs to org #{user.organization_id}, resource belongs to org #{target_org_id}",
                        severity=DenialSeverity.HIGH,
                        user=user, action=action, resource=resource, purpose=purpose
                    )

        # 9. Consent Scope Constraints
        patient_consent_scope = context.get('patient_consent_scope', ConsentScope.FULL_RECORD)
        if patient_consent_scope == ConsentScope.RESTRICTED and not is_break_glass:
            if action in [Action.CLINICAL_READ, Action.CLINICAL_WRITE]:
                return cls._denial(
                    reason_code="AUTH_DENIED_CONSENT_RESTRICTED",
                    reason_detail="Patient has placed RESTRICTED consent on clinical disclosures. Access requires patient re-authorization or emergency break-glass.",
                    severity=DenialSeverity.HIGH,
                    user=user, action=action, resource=resource, purpose=purpose
                )

        # 10. ALLOWED DECISION
        return AuthorizationDecision(
            is_allowed=True,
            reason_code=ReasonCode.AUTH_ALLOWED,
            reason_detail="Policy evaluation successful: Authorized",
            policy=cls.POLICY_VERSION,
            user_id=user.id,
            user_role=role,
            tenant_org_id=user.organization_id,
            target_org_id=cls._extract_resource_org_id(resource),
            resource_type=resource.__class__.__name__ if resource else 'System',
            resource_id=str(getattr(resource, 'id', '')) if resource else '',
            action=action,
            purpose=purpose,
            consent_scope=requested_scope,
            is_break_glass=is_break_glass,
            severity="NONE",
            timestamp=now
        )

    @classmethod
    def _get_valid_purposes_for_role(cls, role: str) -> Set[str]:
        if role in [UserRole.DOCTOR, UserRole.NURSE, UserRole.PHARMACIST]:
            return {PurposeCode.DIRECT_CARE, PurposeCode.CARE_COORDINATION, PurposeCode.EMERGENCY_OVERRIDE}
        if role == UserRole.CARE_COORDINATOR:
            return {PurposeCode.CARE_COORDINATION, PurposeCode.DIRECT_CARE}
        if role in [UserRole.COMPLIANCE_OFFICER, UserRole.SECURITY_ADMIN]:
            return {PurposeCode.COMPLIANCE_AUDIT, PurposeCode.ADMINISTRATIVE_MANAGEMENT}
        if role in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.INTEGRATION_ADMIN, UserRole.ORG_ADMIN]:
            return {PurposeCode.ADMINISTRATIVE_MANAGEMENT, PurposeCode.PUBLIC_HEALTH_REPORTING, PurposeCode.CARE_COORDINATION}
        if role in [UserRole.VOLUNTEER, UserRole.AMBULANCE_DRIVER]:
            return {PurposeCode.DIRECT_CARE, PurposeCode.CARE_COORDINATION, PurposeCode.EMERGENCY_OVERRIDE}
        return {PurposeCode.DIRECT_CARE}

    @classmethod
    def _extract_resource_org_id(cls, resource: Any) -> Optional[int]:
        if hasattr(resource, 'organization_id') and resource.organization_id is not None:
            return resource.organization_id
        if hasattr(resource, 'organization') and resource.organization is not None:
            return getattr(resource.organization, 'id', None)
        if hasattr(resource, 'patient') and getattr(resource, 'patient', None) is not None:
            return getattr(resource.patient, 'organization_id', None)
        return None

    @classmethod
    def _denial(
        cls,
        reason_code: str,
        reason_detail: str,
        severity: str,
        user: Optional[User],
        action: str,
        resource: Optional[Any],
        purpose: str
    ) -> AuthorizationDecision:
        now = timezone.now()
        user_id = getattr(user, 'id', None) if user and getattr(user, 'is_authenticated', False) else None
        user_role = getattr(user, 'role', 'UNAUTHENTICATED') if user and getattr(user, 'is_authenticated', False) else 'UNAUTHENTICATED'
        tenant_org_id = getattr(user, 'organization_id', None) if user and getattr(user, 'is_authenticated', False) else None
        target_org_id = cls._extract_resource_org_id(resource)
        res_type = resource.__class__.__name__ if resource else 'System'
        res_id = str(getattr(resource, 'id', '')) if resource else ''

        # Automatically log high/critical denials
        from apps.authentication.models import AuthorizationDenialAudit
        try:
            AuthorizationDenialAudit.objects.create(
                user=user if user and getattr(user, 'is_authenticated', False) else None,
                user_role=user_role,
                attempted_action=action,
                target_resource_type=res_type,
                target_resource_id=res_id,
                severity=severity,
                denial_reason=reason_detail,
                tenant_org_id=tenant_org_id,
                target_org_id=target_org_id
            )
        except Exception:
            pass

        return AuthorizationDecision(
            is_allowed=False,
            reason_code=reason_code,
            reason_detail=reason_detail,
            policy=cls.POLICY_VERSION,
            user_id=user_id,
            user_role=user_role,
            tenant_org_id=tenant_org_id,
            target_org_id=target_org_id,
            resource_type=res_type,
            resource_id=res_id,
            action=action,
            purpose=purpose,
            severity=severity,
            timestamp=now
        )

    @classmethod
    def evaluate_service_principal(
        cls,
        principal_name: str,
        action: str,
        resource: Optional[Any] = None,
        purpose: str = PurposeCode.DIRECT_CARE,
        context: Optional[Dict[str, Any]] = None
    ) -> AuthorizationDecision:
        """
        Specialized PDP evaluation for non-human system service principals.
        Hard-enforces machine authority boundaries (e.g. CDS cannot write Rx, SRE cannot read PHI).
        """
        now = timezone.now()
        context = context or {}

        # 1. Unknown or Inactive Principal Defense
        if principal_name not in ServicePrincipal.values:
            return cls._denial(
                reason_code="AUTH_DENIED_UNKNOWN_SERVICE_PRINCIPAL",
                reason_detail=f"Unknown service principal '{principal_name}'",
                severity=DenialSeverity.CRITICAL,
                user=None, action=action, resource=resource, purpose=purpose
            )

        # 2. Hard Clinical Invariant: Service Principals CANNOT autonomously write prescriptions or diagnoses
        if action in [Action.PRESCRIPTION_SIGN, Action.CLINICAL_WRITE]:
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                reason_detail=f"Safety boundary: Service principal '{principal_name}' is hard-blocked from autonomous clinical write or prescription signing",
                severity=DenialSeverity.CRITICAL,
                user=None, action=action, resource=resource, purpose=purpose
            )

        # 3. SRE Privacy Invariant: SRE worker cannot read patient clinical records
        if principal_name == ServicePrincipal.SERVICE_SYSTEM_SRE:
            if action in [Action.CLINICAL_READ, Action.VITAL_READ]:
                return cls._denial(
                    reason_code="AUTH_DENIED_SRE_PHI_BARRIER",
                    reason_detail="SRE telemetry service is barred from accessing PHI or clinical records",
                    severity=DenialSeverity.HIGH,
                    user=None, action=action, resource=resource, purpose=purpose
                )

        # 4. Role Assignment Barrier
        if action in [Action.USER_UPDATE_ROLE, Action.USER_CREATE]:
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_PRIVILEGE_ESCALATION,
                reason_detail="Service principals cannot modify user roles",
                severity=DenialSeverity.CRITICAL,
                user=None, action=action, resource=resource, purpose=purpose
            )

        # 5. ALLOWED Service Principal Decision
        return AuthorizationDecision(
            is_allowed=True,
            reason_code=ReasonCode.AUTH_ALLOWED,
            reason_detail=f"Service principal '{principal_name}' authorized for {action}",
            policy=f"{cls.POLICY_VERSION}-ServicePrincipal",
            user_id=None,
            user_role=principal_name,
            tenant_org_id=None,
            target_org_id=cls._extract_resource_org_id(resource),
            resource_type=resource.__class__.__name__ if resource else 'System',
            resource_id=str(getattr(resource, 'id', '')) if resource else '',
            action=action,
            purpose=purpose,
            consent_scope=ConsentScope.FULL_RECORD,
            is_break_glass=False,
            severity="NONE",
            timestamp=now
        )

    @classmethod
    def evaluate_external_actor(
        cls,
        actor_name: str,
        action: str,
        resource: Optional[Any] = None,
        purpose: str = PurposeCode.PUBLIC_HEALTH_REPORTING
    ) -> AuthorizationDecision:
        """
        Specialized PDP evaluation for external gateways (ABDM, Notification, Maps).
        """
        now = timezone.now()
        if actor_name not in ExternalActor.values:
            return cls._denial(
                reason_code="AUTH_DENIED_UNKNOWN_EXTERNAL_ACTOR",
                reason_detail=f"Unknown external actor '{actor_name}'",
                severity=DenialSeverity.CRITICAL,
                user=None, action=action, resource=resource, purpose=purpose
            )

        if action in [Action.PRESCRIPTION_SIGN, Action.CLINICAL_WRITE, Action.USER_UPDATE_ROLE]:
            return cls._denial(
                reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                reason_detail=f"External gateway '{actor_name}' cannot perform clinical write or user administrative actions",
                severity=DenialSeverity.CRITICAL,
                user=None, action=action, resource=resource, purpose=purpose
            )

        return AuthorizationDecision(
            is_allowed=True,
            reason_code=ReasonCode.AUTH_ALLOWED,
            reason_detail=f"External actor '{actor_name}' authorized for {action}",
            policy=f"{cls.POLICY_VERSION}-ExternalActor",
            user_id=None,
            user_role=actor_name,
            tenant_org_id=None,
            target_org_id=cls._extract_resource_org_id(resource),
            resource_type=resource.__class__.__name__ if resource else 'System',
            resource_id=str(getattr(resource, 'id', '')) if resource else '',
            action=action,
            purpose=purpose,
            consent_scope=ConsentScope.FULL_RECORD,
            is_break_glass=False,
            severity="NONE",
            timestamp=now
        )

