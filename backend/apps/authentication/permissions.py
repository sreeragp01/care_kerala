from rest_framework import permissions
from .models import UserRole
from .authorization_service import AuthorizationService, Action

class IsSuperAdmin(permissions.BasePermission):
    """Allows access only to Super Admins."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == UserRole.SUPER_ADMIN)


class IsPlatformAdmin(permissions.BasePermission):
    """Allows access to Platform Admins & Super Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN]
        )


class IsSecurityAdmin(permissions.BasePermission):
    """Allows access to Security Admins & Super Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.SECURITY_ADMIN]
        )


class IsIntegrationAdmin(permissions.BasePermission):
    """Allows access to Integration Admins & Super Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.INTEGRATION_ADMIN]
        )


class IsOrgAdmin(permissions.BasePermission):
    """Allows access to Organization Admins, Owners, and Super/Platform Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.ORGANIZATION_OWNER, UserRole.ORG_ADMIN]
        )


class IsCareCoordinator(permissions.BasePermission):
    """Allows access to Care Coordinators, Org Admins, and Super Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.ORG_ADMIN, UserRole.CARE_COORDINATOR]
        )


class IsComplianceOfficer(permissions.BasePermission):
    """Allows access to Compliance Officers, Security Admins, and Super Admins."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.SECURITY_ADMIN, UserRole.COMPLIANCE_OFFICER]
        )


class IsClinicalStaff(permissions.BasePermission):
    """Allows access to Doctors and Nurses."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.SUPER_ADMIN, UserRole.DOCTOR, UserRole.NURSE]
        )


class IsDoctorOnly(permissions.BasePermission):
    """Allows access strictly to Doctors."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role == UserRole.DOCTOR
        )


class IsPharmacistOnly(permissions.BasePermission):
    """Allows access to Pharmacists."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and 
            request.user.role in [UserRole.PHARMACIST, UserRole.DOCTOR]
        )


class IsSameOrganizationTenant(permissions.BasePermission):
    """Ensures user only accesses records belonging to their assigned organization unless Super Admin."""
    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.role == UserRole.SUPER_ADMIN:
            return True
        
        target_org_id = AuthorizationService._extract_organization_id(obj)
        return bool(target_org_id and target_org_id == request.user.organization_id)


def CanPerformAction(action_name: str):
    """Factory creating DRF permission classes evaluated dynamically by AuthorizationService."""
    class DynamicActionPermission(permissions.BasePermission):
        def has_permission(self, request, view):
            context = {'ip_address': request.META.get('REMOTE_ADDR', '')}
            allowed, _ = AuthorizationService.can(request.user, action_name, None, context)
            return allowed

        def has_object_permission(self, request, view, obj):
            context = {'ip_address': request.META.get('REMOTE_ADDR', '')}
            allowed, _ = AuthorizationService.can(request.user, action_name, obj, context)
            return allowed
            
    return DynamicActionPermission
