from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from apps.authentication.models import User, UserRole, AuthorizationDenialAudit
from apps.authentication.authorization_service import AuthorizationService
from apps.authentication.permissions import CanPerformAction, IsOrgAdmin
from apps.organizations.models import Organization
from apps.patients.models import Patient, CareTask

class OrgAdminDashboardView(APIView):
    """
    Tenant-level operational dashboard for ORG_ADMIN.
    Returns staff stats, patient count, open care tasks, and operational state.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('org.manage')]

    def get(self, request):
        user = request.user
        org = user.organization
        if not org:
            return Response(
                {"error": "User does not belong to any organization."},
                status=status.HTTP_400_BAD_REQUEST
            )

        staff_qs = User.objects.filter(organization=org)
        patient_count = Patient.objects.filter(organization=org).count()
        task_count = CareTask.objects.filter(organization=org, status__in=['OPEN', 'IN_PROGRESS', 'ESCALATED']).count()

        role_breakdown = {}
        for role_choice, _ in UserRole.choices:
            count = staff_qs.filter(role=role_choice, is_active=True, is_suspended=False).count()
            if count > 0:
                role_breakdown[role_choice] = count

        return Response({
            "organization_id": org.id,
            "organization_name": org.name,
            "registration_number": org.registration_number,
            "district": org.district,
            "status": org.status,
            "is_operational": org.is_operational(),
            "total_staff": staff_qs.count(),
            "active_staff": staff_qs.filter(is_active=True, is_suspended=False).count(),
            "suspended_staff": staff_qs.filter(is_suspended=True).count(),
            "total_patients": patient_count,
            "active_care_tasks": task_count,
            "staff_by_role": role_breakdown,
        }, status=status.HTTP_200_OK)


class OrgAdminStaffListView(APIView):
    """
    Lists staff members strictly within the caller's organization (Tenant Isolated).
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('org.manage')]

    def get(self, request):
        user = request.user
        org = user.organization
        if not org:
            return Response({"error": "No tenant organization bound to user."}, status=status.HTTP_400_BAD_REQUEST)

        role_filter = request.query_params.get('role')
        staff_qs = User.objects.filter(organization=org)
        if role_filter:
            staff_qs = staff_qs.filter(role=role_filter)

        staff_data = [
            {
                "id": s.id,
                "username": s.username,
                "email": s.email,
                "role": s.role,
                "first_name": s.first_name,
                "last_name": s.last_name,
                "department": s.department,
                "service_area": s.service_area,
                "medical_council_reg_no": s.medical_council_reg_no,
                "is_active": s.is_active,
                "is_suspended": s.is_suspended,
                "date_joined": s.date_joined.isoformat() if s.date_joined else None,
            }
            for s in staff_qs.order_by('-date_joined')
        ]
        return Response({"staff": staff_data, "count": len(staff_data)}, status=status.HTTP_200_OK)


class OrgAdminStaffCreateView(APIView):
    """
    Creates/onboards a staff member into the caller's organization.
    Prevents privilege escalation to platform roles.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('org.manage')]

    def post(self, request):
        caller = request.user
        org = caller.organization
        if not org:
            return Response({"error": "Caller has no organization."}, status=status.HTTP_400_BAD_REQUEST)

        username = request.data.get('username')
        email = request.data.get('email')
        password = request.data.get('password', 'CareLink@2026Default!')
        role = request.data.get('role', UserRole.NURSE)
        department = request.data.get('department', '')
        service_area = request.data.get('service_area', '')
        medical_council_reg_no = request.data.get('medical_council_reg_no', '')

        if not username or not email:
            return Response({"error": "Username and email are required."}, status=status.HTTP_400_BAD_REQUEST)

        # PLATFORM ROLES CANNOT BE ASSIGNED BY ORG_ADMIN (Privilege escalation guard)
        platform_roles = [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]
        if role in platform_roles:
            decision = AuthorizationService.evaluate(
                user=caller,
                action="user.create",
                context={"target_role": role, "target_org": org.id}
            )
            return Response({
                "error": "Privilege escalation violation: Org Admin cannot assign platform-level administration roles.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        if User.objects.filter(username=username).exists():
            return Response({"error": f"Username '{username}' already exists."}, status=status.HTTP_400_BAD_REQUEST)

        new_user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            role=role,
            organization=org,
            department=department,
            service_area=service_area,
            medical_council_reg_no=medical_council_reg_no,
            is_active=True,
            is_suspended=False
        )

        return Response({
            "message": f"Staff member '{new_user.username}' successfully created under {org.name}.",
            "user": {
                "id": new_user.id,
                "username": new_user.username,
                "email": new_user.email,
                "role": new_user.role,
                "organization_id": org.id,
                "department": new_user.department,
                "service_area": new_user.service_area,
                "medical_council_reg_no": new_user.medical_council_reg_no,
            }
        }, status=status.HTTP_201_CREATED)


class OrgAdminStaffUpdateView(APIView):
    """
    Updates staff profile, role, or suspension status within tenant boundary.
    Enforces tenant isolation and anti-privilege-escalation.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('org.manage')]

    def patch(self, request, user_id):
        caller = request.user
        caller_org = caller.organization
        if not caller_org:
            return Response({"error": "Caller has no organization."}, status=status.HTTP_400_BAD_REQUEST)

        target_user = get_object_or_404(User, pk=user_id)

        # TENANT ISOLATION CHECK
        if target_user.organization_id != caller_org.id:
            decision = AuthorizationService.evaluate(
                user=caller,
                action="user.update_role",
                resource=target_user
            )
            return Response({
                "error": "Tenant isolation violation: Cannot modify staff belonging to another organization.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        new_role = request.data.get('role')
        if new_role:
            platform_roles = [UserRole.SUPER_ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SECURITY_ADMIN, UserRole.INTEGRATION_ADMIN]
            if new_role in platform_roles:
                decision = AuthorizationService.evaluate(
                    user=caller,
                    action="user.update_role",
                    resource=target_user,
                    context={"target_role": new_role}
                )
                return Response({
                    "error": "Privilege escalation violation: Org Admin cannot assign platform-level administration roles.",
                    "reason_code": decision.reason_code,
                }, status=status.HTTP_403_FORBIDDEN)
            target_user.role = new_role

        if 'is_suspended' in request.data:
            target_user.is_suspended = bool(request.data['is_suspended'])
        if 'is_active' in request.data:
            target_user.is_active = bool(request.data['is_active'])
        if 'department' in request.data:
            target_user.department = str(request.data['department'])
        if 'service_area' in request.data:
            target_user.service_area = str(request.data['service_area'])
        if 'medical_council_reg_no' in request.data:
            target_user.medical_council_reg_no = str(request.data['medical_council_reg_no'])

        target_user.save()

        return Response({
            "message": f"Staff member '{target_user.username}' updated successfully.",
            "user": {
                "id": target_user.id,
                "username": target_user.username,
                "role": target_user.role,
                "department": target_user.department,
                "service_area": target_user.service_area,
                "is_suspended": target_user.is_suspended,
                "is_active": target_user.is_active,
            }
        }, status=status.HTTP_200_OK)


class OrgAdminOperationalReportView(APIView):
    """
    Returns operational report for the organization.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('org.manage')]

    def get(self, request):
        caller = request.user
        org = caller.organization
        if not org:
            return Response({"error": "Caller has no organization."}, status=status.HTTP_400_BAD_REQUEST)

        tasks = CareTask.objects.filter(organization=org)
        patients = Patient.objects.filter(organization=org)

        priority_stats = {
            "CRITICAL": tasks.filter(priority="CRITICAL").count(),
            "HIGH": tasks.filter(priority="HIGH").count(),
            "NORMAL": tasks.filter(priority="NORMAL").count(),
            "LOW": tasks.filter(priority="LOW").count(),
        }

        task_status_stats = {
            "OPEN": tasks.filter(status="OPEN").count(),
            "IN_PROGRESS": tasks.filter(status="IN_PROGRESS").count(),
            "COMPLETED": tasks.filter(status="COMPLETED").count(),
            "ESCALATED": tasks.filter(status="ESCALATED").count(),
            "CANCELLED": tasks.filter(status="CANCELLED").count(),
        }

        return Response({
            "organization": org.name,
            "district": org.district,
            "status": org.status,
            "total_registered_patients": patients.count(),
            "total_care_tasks": tasks.count(),
            "tasks_by_priority": priority_stats,
            "tasks_by_status": task_status_stats,
            "staff_count": User.objects.filter(organization=org, is_active=True).count(),
        }, status=status.HTTP_200_OK)
