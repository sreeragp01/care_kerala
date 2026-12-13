from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.patients.models import Patient, CareTask, CareTaskPriority, CareTaskStatus, CareTaskType
from apps.authentication.models import User, UserRole
from apps.authentication.authorization_service import AuthorizationService, Action, ReasonCode
from apps.authentication.permissions import CanPerformAction

class CoordinatorDashboardView(APIView):
    """
    Care Coordinator Workload & Task Operations Dashboard.
    Provides actionable insights on open, critical, escalated, and overdue tasks.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.read')]

    def get(self, request):
        user = request.user
        org = user.organization

        if user.role == UserRole.SUPER_ADMIN:
            tasks_qs = CareTask.objects.all()
            patients_qs = Patient.objects.all()
        elif org:
            tasks_qs = CareTask.objects.filter(organization=org)
            patients_qs = Patient.objects.filter(organization=org)
        else:
            return Response({"error": "User has no bound organization."}, status=status.HTTP_400_BAD_REQUEST)

        total_tasks = tasks_qs.count()
        open_tasks = tasks_qs.filter(status__in=[CareTaskStatus.PENDING, CareTaskStatus.IN_PROGRESS, CareTaskStatus.ESCALATED]).count()
        critical_tasks = tasks_qs.filter(priority=CareTaskPriority.CRITICAL, status__in=[CareTaskStatus.PENDING, CareTaskStatus.IN_PROGRESS, CareTaskStatus.ESCALATED]).count()
        escalated_tasks = tasks_qs.filter(is_escalated=True, status__in=[CareTaskStatus.PENDING, CareTaskStatus.IN_PROGRESS, CareTaskStatus.ESCALATED]).count()
        completed_tasks = tasks_qs.filter(status=CareTaskStatus.COMPLETED).count()

        # Overdue tasks (due_date in the past and not completed/cancelled)
        now = timezone.now()
        overdue_tasks = tasks_qs.filter(
            due_date__lt=now,
            status__in=[CareTaskStatus.PENDING, CareTaskStatus.IN_PROGRESS, CareTaskStatus.ESCALATED]
        ).count()

        # Breakdown by type
        by_type = {}
        for choice_val, _ in CareTaskType.choices:
            count = tasks_qs.filter(task_type=choice_val).count()
            if count > 0:
                by_type[choice_val] = count

        return Response({
            "organization_id": org.id if org else None,
            "total_tasks": total_tasks,
            "active_open_tasks": open_tasks,
            "critical_tasks": critical_tasks,
            "escalated_tasks": escalated_tasks,
            "overdue_tasks": overdue_tasks,
            "completed_tasks": completed_tasks,
            "total_monitored_patients": patients_qs.count(),
            "tasks_by_type": by_type,
        }, status=status.HTTP_200_OK)


class CoordinatorTaskListView(APIView):
    """
    Lists CareTasks with filtering by priority, status, task_type, patient_id.
    Enforces strict tenant boundary.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.read')]

    def get(self, request):
        user = request.user
        org = user.organization

        if user.role == UserRole.SUPER_ADMIN:
            qs = CareTask.objects.all()
        elif org:
            qs = CareTask.objects.filter(organization=org)
        else:
            return Response({"error": "User has no bound organization."}, status=status.HTTP_400_BAD_REQUEST)

        status_filter = request.query_params.get('status')
        priority_filter = request.query_params.get('priority')
        task_type_filter = request.query_params.get('task_type')
        patient_id = request.query_params.get('patient_id')

        if status_filter:
            qs = qs.filter(status=status_filter)
        if priority_filter:
            qs = qs.filter(priority=priority_filter)
        if task_type_filter:
            qs = qs.filter(task_type=task_type_filter)
        if patient_id:
            qs = qs.filter(patient_id=patient_id)

        task_list = [
            {
                "id": t.id,
                "patient_id": t.patient_id,
                "patient_name": t.patient.name,
                "patient_code": t.patient.patient_id_code,
                "task_type": t.task_type,
                "title": t.title,
                "description": t.description,
                "priority": t.priority,
                "status": t.status,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "assigned_to_user_id": t.assigned_to_user_id,
                "assigned_to_username": t.assigned_to_user.username if t.assigned_to_user else None,
                "assigned_to_role": t.assigned_to_role,
                "is_escalated": t.is_escalated,
                "escalation_reason": t.escalation_reason,
                "completion_evidence": t.completion_evidence,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in qs.select_related('patient', 'assigned_to_user')[:100]
        ]

        return Response({"tasks": task_list, "count": len(task_list)}, status=status.HTTP_200_OK)


class CoordinatorTaskCreateView(APIView):
    """
    Manually creates a new CareTask for a patient within caller's organization.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.create')]

    def post(self, request):
        user = request.user
        org = user.organization

        patient_id = request.data.get('patient_id')
        if not patient_id:
            return Response({"error": "patient_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        patient = get_object_or_404(Patient, pk=patient_id)

        # Cross-tenant check
        if org and patient.organization_id != org.id and user.role != UserRole.SUPER_ADMIN:
            decision = AuthorizationService.evaluate(
                user=user,
                action=Action.CARETASK_CREATE,
                resource=patient
            )
            return Response({
                "error": "Tenant boundary violation: Cannot create task for patient in another organization.",
                "reason_code": decision.reason_code,
            }, status=status.HTTP_403_FORBIDDEN)

        title = request.data.get('title', 'Manual Care Task')
        description = request.data.get('description', '')
        task_type = request.data.get('task_type', CareTaskType.GENERAL)
        priority = request.data.get('priority', CareTaskPriority.MEDIUM)
        assigned_to_role = request.data.get('assigned_to_role', '')
        assigned_to_user_id = request.data.get('assigned_to_user_id')

        assigned_user = None
        if assigned_to_user_id:
            assigned_user = get_object_or_404(User, pk=assigned_to_user_id)
            if org and assigned_user.organization_id != org.id:
                return Response({
                    "error": "Cannot assign task to a staff member in another organization.",
                    "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT,
                }, status=status.HTTP_403_FORBIDDEN)

        task = CareTask.objects.create(
            patient=patient,
            organization=patient.organization,
            title=title,
            description=description,
            task_type=task_type,
            priority=priority,
            status=CareTaskStatus.PENDING,
            assigned_to_user=assigned_user,
            assigned_to_role=assigned_to_role,
            created_by=user
        )

        return Response({
            "message": f"CareTask #{task.id} created successfully.",
            "task_id": task.id,
            "patient_name": patient.name,
            "title": task.title,
            "priority": task.priority,
            "status": task.status,
        }, status=status.HTTP_201_CREATED)


class CoordinatorTaskAssignView(APIView):
    """
    Assigns an existing CareTask to a specific staff member.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.assign')]

    def patch(self, request, task_id):
        user = request.user
        org = user.organization
        task = get_object_or_404(CareTask, pk=task_id)

        # Cross-tenant check on task
        if org and task.organization_id != org.id and user.role != UserRole.SUPER_ADMIN:
            return Response({
                "error": "Tenant boundary violation: Cannot modify task in another organization.",
                "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT,
            }, status=status.HTTP_403_FORBIDDEN)

        assigned_to_user_id = request.data.get('assigned_to_user_id')
        assigned_to_role = request.data.get('assigned_to_role', '')

        if assigned_to_user_id:
            assigned_user = get_object_or_404(User, pk=assigned_to_user_id)
            if org and assigned_user.organization_id != org.id:
                return Response({
                    "error": "Cannot assign task to a user belonging to another organization.",
                    "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT,
                }, status=status.HTTP_403_FORBIDDEN)
            task.assigned_to_user = assigned_user
            task.assigned_to_role = assigned_to_role or assigned_user.role

        if assigned_to_role and not assigned_to_user_id:
            task.assigned_to_role = assigned_to_role

        if task.status == CareTaskStatus.PENDING:
            task.status = CareTaskStatus.IN_PROGRESS

        task.save()

        return Response({
            "message": f"Task #{task.id} assigned successfully.",
            "task_id": task.id,
            "assigned_to_username": task.assigned_to_user.username if task.assigned_to_user else None,
            "assigned_to_role": task.assigned_to_role,
            "status": task.status,
        }, status=status.HTTP_200_OK)


class CoordinatorTaskEscalateView(APIView):
    """
    Escalates an existing CareTask to CRITICAL priority with reason documentation.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.escalate')]

    def post(self, request, task_id):
        user = request.user
        org = user.organization
        task = get_object_or_404(CareTask, pk=task_id)

        if org and task.organization_id != org.id and user.role != UserRole.SUPER_ADMIN:
            return Response({
                "error": "Tenant boundary violation: Cannot escalate task in another organization.",
                "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT,
            }, status=status.HTTP_403_FORBIDDEN)

        reason = request.data.get('reason', 'Clinical/Operational escalation by Care Coordinator')
        task.priority = CareTaskPriority.CRITICAL
        task.status = CareTaskStatus.ESCALATED
        task.is_escalated = True
        task.escalation_reason = reason
        task.save()

        return Response({
            "message": f"Task #{task.id} escalated to CRITICAL priority.",
            "task_id": task.id,
            "priority": task.priority,
            "status": task.status,
            "is_escalated": task.is_escalated,
            "escalation_reason": task.escalation_reason,
        }, status=status.HTTP_200_OK)


class CoordinatorTaskCompleteView(APIView):
    """
    Completes a CareTask with verified completion notes / evidence.
    """
    permission_classes = [permissions.IsAuthenticated, CanPerformAction('caretask.complete')]

    def post(self, request, task_id):
        user = request.user
        org = user.organization
        task = get_object_or_404(CareTask, pk=task_id)

        if org and task.organization_id != org.id and user.role != UserRole.SUPER_ADMIN:
            return Response({
                "error": "Tenant boundary violation: Cannot complete task in another organization.",
                "reason_code": ReasonCode.AUTH_DENIED_CROSS_TENANT,
            }, status=status.HTTP_403_FORBIDDEN)

        completion_evidence = request.data.get('completion_evidence', 'Completed as required.')
        task.status = CareTaskStatus.COMPLETED
        task.completion_evidence = completion_evidence
        task.completed_at = timezone.now()
        task.save()

        return Response({
            "message": f"Task #{task.id} completed successfully.",
            "task_id": task.id,
            "status": task.status,
            "completed_at": task.completed_at.isoformat(),
            "completion_evidence": task.completion_evidence,
        }, status=status.HTTP_200_OK)
