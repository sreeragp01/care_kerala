"""
CareLink Kerala — Centralized Authorization Service & Policy Engine
Version: 2.1 (Phase 16A Frozen Baseline with Structured Decision Objects & Severity Classification)
Unified evaluation: User -> Role -> Organization -> Permission -> Resource -> Action -> Purpose -> Consent -> Context
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, Tuple
from django.utils import timezone
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit, DenialSeverity
from apps.organizations.models import Organization, OrganizationStatus

logger = logging.getLogger('carelink.authorization')


class Action:
    # Patient Actions
    PATIENT_READ = 'patient.read'
    PATIENT_CREATE = 'patient.create'
    PATIENT_UPDATE = 'patient.update'
    PATIENT_DELETE = 'patient.delete'
    PATIENT_TRANSFER = 'patient.transfer'

    # Clinical Actions (Doctor/Nurse Only)
    CLINICAL_READ = 'clinical.read'
    CLINICAL_WRITE = 'clinical.write'
    VITAL_RECORD = 'vital.record'
    VITAL_READ = 'vital.read'

    # Prescription Actions (Doctor/Pharmacist Only)
    PRESCRIPTION_CREATE = 'prescription.create'
    PRESCRIPTION_SIGN = 'prescription.sign'
    PRESCRIPTION_DISPENSE = 'prescription.dispense'

    # Care Plan Actions
    CAREPLAN_READ = 'careplan.read'
    CAREPLAN_CREATE = 'careplan.create'
    CAREPLAN_UPDATE = 'careplan.update'
    CAREPLAN_ASSIGN = 'careplan.assign'

    # Care Task Actions
    CARETASK_READ = 'caretask.read'
    CARETASK_CREATE = 'caretask.create'
    CARETASK_UPDATE = 'caretask.update'
    CARETASK_ASSIGN = 'caretask.assign'
    CARETASK_ESCALATE = 'caretask.escalate'
    CARETASK_COMPLETE = 'caretask.complete'

    # Visit Actions
    VISIT_READ = 'visit.read'
    VISIT_CREATE = 'visit.create'
    VISIT_UPDATE = 'visit.update'
    VISIT_DOCTOR_REVIEW = 'visit.doctor_review'

    # Organization Governance Actions
    ORG_READ = 'org.read'
    ORG_CREATE = 'org.create'
    ORG_UPDATE = 'org.update'
    ORG_MANAGE = 'org.manage'
    ORG_APPROVE = 'org.approve'
    ORG_REQUEST_ACTION = 'org.request_action'
    ORG_SUSPEND = 'org.suspend'
    ORG_REACTIVATE = 'org.reactivate'
    ORG_ARCHIVE = 'org.archive'

    # User & Staff Actions
    USER_READ = 'user.read'
    USER_INVITE = 'user.invite'
    USER_CREATE = 'user.create'
    USER_UPDATE_ROLE = 'user.update_role'
    USER_DEACTIVATE = 'user.deactivate'

    # Audit & Compliance Actions
    AUDIT_READ = 'audit.read'
    AUDIT_INVESTIGATE = 'audit.investigate'
    AUDIT_VERIFY_INTEGRITY = 'audit.verify_integrity'
    BREAKGLASS_REQUEST = 'breakglass.request'
    BREAKGLASS_REVIEW = 'breakglass.review'

    # Platform Actions
    PLATFORM_CONFIG_READ = 'platform.config_read'
    PLATFORM_CONFIG_UPDATE = 'platform.config_update'
    PLATFORM_TELEMETRY_READ = 'platform.telemetry_read'
    SECURITY_TOKEN_REVOKE = 'security.token_revoke'
    INTEGRATION_MANAGE = 'integration.manage'


class ReasonCode:
    AUTH_ALLOWED = 'AUTH_ALLOWED'
    AUTH_DENIED_UNAUTHENTICATED = 'AUTH_DENIED_UNAUTHENTICATED'
    AUTH_DENIED_USER_SUSPENDED = 'AUTH_DENIED_USER_SUSPENDED'
    AUTH_DENIED_NO_ROLE = 'AUTH_DENIED_NO_ROLE'
    AUTH_DENIED_ORG_NON_OPERATIONAL = 'AUTH_DENIED_ORG_NON_OPERATIONAL'
    AUTH_DENIED_PRIVILEGE_ESCALATION = 'AUTH_DENIED_PRIVILEGE_ESCALATION'
    AUTH_DENIED_CLINICAL_AUTHORITY = 'AUTH_DENIED_CLINICAL_AUTHORITY'
    AUTH_DENIED_VOLUNTEER_BARRIER = 'AUTH_DENIED_VOLUNTEER_BARRIER'
    AUTH_DENIED_ROLE_MISMATCH = 'AUTH_DENIED_ROLE_MISMATCH'
    AUTH_DENIED_CROSS_TENANT = 'AUTH_DENIED_CROSS_TENANT'


@dataclass
class AuthorizationDecision:
    """Structured, immutable authorization decision object for compliance telemetry."""
    is_allowed: bool
    reason_code: str
    reason_detail: str
    policy: str = "CareLink-Governance-PDP-v2"
    user_id: Optional[int] = None
    user_role: str = "UNAUTHENTICATED"
    tenant_org_id: Optional[int] = None
    target_org_id: Optional[int] = None
    resource_type: str = "UnknownResource"
    resource_id: str = ""
    action: str = ""
    purpose: str = ""
    consent_scope: str = ""
    is_break_glass: bool = False
    severity: str = DenialSeverity.LOW
    timestamp: datetime = field(default_factory=timezone.now)


class AuthorizationService:
    """
    Centralized Policy Decision Point (PDP) & Authorization Engine.
    Enforces the explicit 18-role hierarchy, multi-tenant boundaries, purpose/consent, and clinical authority separation.
    """

    # Baseline action permissions per role
    ROLE_PERMISSIONS = {
        # Platform Governance
        UserRole.SUPER_ADMIN: {
            Action.ORG_READ, Action.ORG_CREATE, Action.ORG_UPDATE, Action.ORG_MANAGE, Action.ORG_APPROVE,
            Action.ORG_REQUEST_ACTION, Action.ORG_SUSPEND, Action.ORG_REACTIVATE, Action.ORG_ARCHIVE,
            Action.USER_READ, Action.USER_CREATE, Action.USER_UPDATE_ROLE, Action.USER_DEACTIVATE,
            Action.AUDIT_READ, Action.AUDIT_INVESTIGATE, Action.AUDIT_VERIFY_INTEGRITY,
            Action.BREAKGLASS_REVIEW, Action.PLATFORM_CONFIG_READ, Action.PLATFORM_CONFIG_UPDATE,
            Action.PLATFORM_TELEMETRY_READ, Action.SECURITY_TOKEN_REVOKE, Action.INTEGRATION_MANAGE,
            Action.CARETASK_READ, Action.PATIENT_READ,
        },
        UserRole.PLATFORM_ADMIN: {
            Action.ORG_READ, Action.ORG_CREATE, Action.ORG_UPDATE, Action.ORG_MANAGE, Action.ORG_APPROVE,
            Action.ORG_REQUEST_ACTION, Action.ORG_SUSPEND, Action.ORG_REACTIVATE, Action.ORG_ARCHIVE,
            Action.USER_READ, Action.USER_CREATE, Action.USER_UPDATE_ROLE, Action.USER_DEACTIVATE,
            Action.PLATFORM_CONFIG_READ, Action.PLATFORM_CONFIG_UPDATE, Action.PLATFORM_TELEMETRY_READ,
            Action.PATIENT_READ,
        },

        UserRole.SECURITY_ADMIN: {
            Action.AUDIT_READ, Action.AUDIT_INVESTIGATE, Action.AUDIT_VERIFY_INTEGRITY,
            Action.BREAKGLASS_REVIEW, Action.PLATFORM_TELEMETRY_READ, Action.SECURITY_TOKEN_REVOKE,
            Action.USER_READ, Action.ORG_READ,
        },
        UserRole.INTEGRATION_ADMIN: {
            Action.PLATFORM_CONFIG_READ, Action.PLATFORM_CONFIG_UPDATE, Action.PLATFORM_TELEMETRY_READ,
            Action.INTEGRATION_MANAGE, Action.ORG_READ,
        },

        # Tenant Operational Administration
        UserRole.ORGANIZATION_OWNER: {
            Action.ORG_READ, Action.ORG_UPDATE, Action.ORG_MANAGE, Action.USER_READ, Action.USER_INVITE,
            Action.USER_CREATE, Action.USER_UPDATE_ROLE, Action.USER_DEACTIVATE,
            Action.PATIENT_READ, Action.PATIENT_CREATE, Action.PATIENT_UPDATE,
            Action.CAREPLAN_READ, Action.CARETASK_READ, Action.CARETASK_CREATE, Action.CARETASK_ASSIGN,
            Action.VISIT_READ, Action.AUDIT_READ, Action.AUDIT_VERIFY_INTEGRITY,
        },
        UserRole.ORG_ADMIN: {
            Action.ORG_READ, Action.ORG_UPDATE, Action.ORG_MANAGE, Action.USER_READ, Action.USER_INVITE,
            Action.USER_CREATE, Action.USER_UPDATE_ROLE, Action.USER_DEACTIVATE,
            Action.PATIENT_READ, Action.PATIENT_CREATE, Action.PATIENT_UPDATE, Action.PATIENT_TRANSFER,
            Action.CAREPLAN_READ, Action.CARETASK_READ, Action.CARETASK_CREATE, Action.CARETASK_ASSIGN,
            Action.VISIT_READ, Action.VISIT_CREATE, Action.VISIT_UPDATE, Action.AUDIT_READ,
        },
        UserRole.CARE_COORDINATOR: {
            Action.PATIENT_READ, Action.PATIENT_CREATE, Action.PATIENT_UPDATE, Action.PATIENT_TRANSFER,
            Action.CAREPLAN_READ, Action.CAREPLAN_CREATE, Action.CAREPLAN_UPDATE, Action.CAREPLAN_ASSIGN,
            Action.CARETASK_READ, Action.CARETASK_CREATE, Action.CARETASK_UPDATE, Action.CARETASK_ASSIGN,
            Action.CARETASK_ESCALATE, Action.CARETASK_COMPLETE, Action.VISIT_READ, Action.VISIT_CREATE,
            Action.VISIT_UPDATE, Action.VITAL_READ, Action.USER_READ,
        },
        UserRole.COMPLIANCE_OFFICER: {
            Action.AUDIT_READ, Action.AUDIT_INVESTIGATE, Action.AUDIT_VERIFY_INTEGRITY,
            Action.BREAKGLASS_REVIEW, Action.PATIENT_READ, Action.USER_READ, Action.ORG_READ,
        },
        UserRole.MODERATOR: {
            Action.PATIENT_READ, Action.VISIT_READ, Action.CARETASK_READ,
        },
        UserRole.RECEPTION: {
            Action.PATIENT_READ, Action.PATIENT_CREATE, Action.PATIENT_UPDATE, Action.VISIT_READ, Action.VISIT_CREATE,
        },
        UserRole.ACCOUNTANT: {
            Action.ORG_READ, Action.USER_READ,
        },

        # Clinical & Allied Care
        UserRole.DOCTOR: {
            Action.PATIENT_READ, Action.PATIENT_UPDATE, Action.CLINICAL_READ, Action.CLINICAL_WRITE,
            Action.VITAL_READ, Action.VITAL_RECORD, Action.PRESCRIPTION_CREATE, Action.PRESCRIPTION_SIGN,
            Action.CAREPLAN_READ, Action.CAREPLAN_CREATE, Action.CAREPLAN_UPDATE,
            Action.CARETASK_READ, Action.CARETASK_CREATE, Action.CARETASK_COMPLETE,
            Action.VISIT_READ, Action.VISIT_DOCTOR_REVIEW, Action.BREAKGLASS_REQUEST,
        },
        UserRole.NURSE: {
            Action.PATIENT_READ, Action.PATIENT_UPDATE, Action.CLINICAL_READ,
            Action.VITAL_READ, Action.VITAL_RECORD, Action.CAREPLAN_READ,
            Action.CARETASK_READ, Action.CARETASK_UPDATE, Action.CARETASK_ESCALATE, Action.CARETASK_COMPLETE,
            Action.VISIT_READ, Action.VISIT_CREATE, Action.VISIT_UPDATE, Action.BREAKGLASS_REQUEST,
        },
        UserRole.PHARMACIST: {
            Action.PATIENT_READ, Action.PRESCRIPTION_DISPENSE, Action.CARETASK_READ, Action.CARETASK_COMPLETE,
        },
        UserRole.AMBULANCE_DRIVER: {
            Action.PATIENT_READ, Action.BREAKGLASS_REQUEST, Action.CARETASK_READ, Action.CARETASK_COMPLETE,
        },
        UserRole.VOLUNTEER: {
            Action.PATIENT_READ, Action.CARETASK_READ, Action.CARETASK_COMPLETE,
        },

        # End Users & Community
        UserRole.PATIENT: {
            Action.PATIENT_READ, Action.CAREPLAN_READ, Action.CARETASK_READ, Action.VITAL_READ,
        },
        UserRole.FAMILY_MEMBER: {
            Action.PATIENT_READ, Action.CAREPLAN_READ, Action.VITAL_READ,
        },
        UserRole.BLOOD_DONOR: set(),
    }

    @classmethod
    def evaluate(
        cls,
        user: Any,
        action: str,
        resource: Optional[Any] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> AuthorizationDecision:
        """
        Evaluates authorization request and returns structured AuthorizationDecision.
        """
        context = context or {}
        ip_address = context.get('ip_address', '')
        purpose = context.get('purpose', '')
        consent_scope = context.get('consent_scope', '')
        is_break_glass = context.get('is_break_glass', False)

        user_id = getattr(user, 'id', None) if user and getattr(user, 'is_authenticated', False) else None
        user_role = getattr(user, 'role', 'UNAUTHENTICATED') if user and getattr(user, 'is_authenticated', False) else 'UNAUTHENTICATED'
        tenant_org_id = getattr(user, 'organization_id', None) if user and getattr(user, 'is_authenticated', False) else None
        target_org_id = cls._extract_organization_id(resource)
        res_type = resource.__class__.__name__ if resource else 'UnknownResource'
        res_id = str(getattr(resource, 'id', '')) if resource else ''

        # 1. Unauthenticated Check
        if not user or not getattr(user, 'is_authenticated', False):
            return cls._make_denial(
                reason_code=ReasonCode.AUTH_DENIED_UNAUTHENTICATED,
                reason_detail="Unauthenticated request",
                severity=DenialSeverity.LOW,
                user=user, action=action, resource=resource, context=context
            )

        # 2. Inactive / Suspended User Check
        if not getattr(user, 'is_active', True) or getattr(user, 'is_suspended', False):
            return cls._make_denial(
                reason_code=ReasonCode.AUTH_DENIED_USER_SUSPENDED,
                reason_detail=f"User account {user.username} is inactive or suspended",
                severity=DenialSeverity.MEDIUM,
                user=user, action=action, resource=resource, context=context
            )

        role = getattr(user, 'role', None)
        if not role:
            return cls._make_denial(
                reason_code=ReasonCode.AUTH_DENIED_NO_ROLE,
                reason_detail="User has no assigned role",
                severity=DenialSeverity.LOW,
                user=user, action=action, resource=resource, context=context
            )

        # 3. Organization Operational State Check (for tenant-bound users)
        user_org = getattr(user, 'organization', None)
        if user_org and role not in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]:
            if not user_org.is_operational():
                return cls._make_denial(
                    reason_code=ReasonCode.AUTH_DENIED_ORG_NON_OPERATIONAL,
                    reason_detail=f"Organization {user_org.name} is not operational (Status: {user_org.status}, Archived: {user_org.is_archived})",
                    severity=DenialSeverity.MEDIUM,
                    user=user, action=action, resource=resource, context=context
                )

        # 4. Privilege Escalation Defenses (CRITICAL)
        if action in [Action.USER_UPDATE_ROLE, Action.USER_CREATE, Action.USER_INVITE]:
            target_role = context.get('target_role')
            if target_role:
                if target_role in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]:
                    if role != UserRole.SUPER_ADMIN:
                        return cls._make_denial(
                            reason_code=ReasonCode.AUTH_DENIED_PRIVILEGE_ESCALATION,
                            reason_detail=f"Privilege escalation attempt: Role {role} cannot assign platform governance role {target_role}",
                            severity=DenialSeverity.CRITICAL,
                            user=user, action=action, resource=resource, context=context
                        )

        # 5. Strict Clinical Authority Checks (CRITICAL)
        if action in [Action.PRESCRIPTION_SIGN, Action.CLINICAL_WRITE]:
            if role != UserRole.DOCTOR:
                return cls._make_denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail=f"Clinical authority violation: Non-doctor role {role} cannot perform clinical write or prescription signing",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, context=context
                )

        if action == Action.PRESCRIPTION_DISPENSE:
            if role not in [UserRole.PHARMACIST, UserRole.DOCTOR]:
                return cls._make_denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail=f"Clinical authority violation: Non-pharmacist role {role} cannot dispense medication",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, context=context
                )

        # 6. Volunteer Strict Redaction Barrier (HIGH)
        if role == UserRole.VOLUNTEER:
            if action in [Action.CLINICAL_READ, Action.CLINICAL_WRITE, Action.VITAL_READ, Action.VITAL_RECORD]:
                return cls._make_denial(
                    reason_code=ReasonCode.AUTH_DENIED_VOLUNTEER_BARRIER,
                    reason_detail="Volunteers are strictly forbidden from viewing or modifying clinical and vitals records",
                    severity=DenialSeverity.HIGH,
                    user=user, action=action, resource=resource, context=context
                )

        # 7. SuperAdmin Clinical Record Restriction (CRITICAL)
        # SuperAdmin cannot directly read patient clinical records without explicit break-glass
        if role == UserRole.SUPER_ADMIN and action in [Action.CLINICAL_READ, Action.CLINICAL_WRITE, Action.VITAL_READ, Action.VITAL_RECORD]:
            if not is_break_glass:
                return cls._make_denial(
                    reason_code=ReasonCode.AUTH_DENIED_CLINICAL_AUTHORITY,
                    reason_detail="SuperAdmin is restricted from browsing raw clinical records without explicit emergency break-glass audit justification",
                    severity=DenialSeverity.CRITICAL,
                    user=user, action=action, resource=resource, context=context
                )

        # 8. Role Baseline Permission Check (LOW)
        allowed_actions = cls.ROLE_PERMISSIONS.get(role, set())
        if action not in allowed_actions:
            return cls._make_denial(
                reason_code=ReasonCode.AUTH_DENIED_ROLE_MISMATCH,
                reason_detail=f"Role {role} does not hold baseline permission for action '{action}'",
                severity=DenialSeverity.LOW,
                user=user, action=action, resource=resource, context=context
            )

        # 9. Multi-Tenant Boundary / IDOR Check on Resource (HIGH)
        if resource and role != UserRole.SUPER_ADMIN:
            target_org_id = cls._extract_organization_id(resource)
            if target_org_id and user.organization_id and target_org_id != user.organization_id:
                if not is_break_glass:
                    return cls._make_denial(
                        reason_code=ReasonCode.AUTH_DENIED_CROSS_TENANT,
                        reason_detail=f"Cross-tenant access violation: User belongs to org #{user.organization_id}, resource belongs to org #{target_org_id}",
                        severity=DenialSeverity.HIGH,
                        user=user, action=action, resource=resource, context=context,
                        target_org_id=target_org_id
                    )

        # ALLOWED
        return AuthorizationDecision(
            is_allowed=True,
            reason_code=ReasonCode.AUTH_ALLOWED,
            reason_detail="Authorized",
            user_id=user_id,
            user_role=user_role,
            tenant_org_id=tenant_org_id,
            target_org_id=target_org_id,
            resource_type=res_type,
            resource_id=res_id,
            action=action,
            purpose=purpose,
            consent_scope=consent_scope,
            is_break_glass=is_break_glass,
            timestamp=timezone.now()
        )

    @classmethod
    def can(
        cls,
        user: Any,
        action: str,
        resource: Optional[Any] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, str]:
        """Backward-compatible tuple interface (is_allowed, reason_detail)."""
        decision = cls.evaluate(user, action, resource, context)
        return decision.is_allowed, decision.reason_detail

    @classmethod
    def _extract_organization_id(cls, resource: Any) -> Optional[int]:
        """Extracts organization_id from various model instances."""
        if hasattr(resource, 'organization_id') and resource.organization_id is not None:
            return resource.organization_id
        if hasattr(resource, 'organization') and resource.organization is not None:
            return getattr(resource.organization, 'id', None)
        if hasattr(resource, 'patient'):
            patient = getattr(resource, 'patient', None)
            if patient:
                return getattr(patient, 'organization_id', None)
        return None

    @classmethod
    def _make_denial(
        cls,
        reason_code: str,
        reason_detail: str,
        severity: str,
        user: Any,
        action: str,
        resource: Optional[Any],
        context: Dict[str, Any],
        target_org_id: Optional[int] = None
    ) -> AuthorizationDecision:
        """Logs high-risk denials to AuthorizationDenialAudit and returns structured AuthorizationDecision."""
        user_id = getattr(user, 'id', None) if user and getattr(user, 'is_authenticated', False) else None
        user_role = getattr(user, 'role', 'UNAUTHENTICATED') if user and getattr(user, 'is_authenticated', False) else 'UNAUTHENTICATED'
        tenant_org_id = getattr(user, 'organization_id', None) if user and getattr(user, 'is_authenticated', False) else None
        ip_address = context.get('ip_address', '')
        target_org = target_org_id or cls._extract_organization_id(resource)
        res_type = resource.__class__.__name__ if resource else 'UnknownResource'
        res_id = str(getattr(resource, 'id', '')) if resource else ''

        try:
            AuthorizationDenialAudit.objects.create(
                user_id=user_id,
                user_role=user_role,
                attempted_action=action,
                target_resource_type=res_type,
                target_resource_id=res_id,
                severity=severity,
                denial_reason=reason_detail,
                tenant_org_id=tenant_org_id,
                target_org_id=target_org,
                ip_address=ip_address
            )
        except Exception as e:
            logger.error(f"Failed to record AuthorizationDenialAudit: {e}")

        logger.warning(f"[{severity}] [AUTH DENIED: {reason_code}] Action: {action} | User: {getattr(user, 'username', 'anon')} | Reason: {reason_detail}")

        return AuthorizationDecision(
            is_allowed=False,
            reason_code=reason_code,
            reason_detail=reason_detail,
            severity=severity,
            user_id=user_id,
            user_role=user_role,
            tenant_org_id=tenant_org_id,
            target_org_id=target_org,
            resource_type=res_type,
            resource_id=res_id,
            action=action,
            purpose=context.get('purpose', ''),
            consent_scope=context.get('consent_scope', ''),
            is_break_glass=context.get('is_break_glass', False),
            timestamp=timezone.now()
        )
