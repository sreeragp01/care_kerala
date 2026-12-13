from django.urls import path
from .coordinator_views import (
    CoordinatorDashboardView,
    CoordinatorTaskListView,
    CoordinatorTaskCreateView,
    CoordinatorTaskAssignView,
    CoordinatorTaskEscalateView,
    CoordinatorTaskCompleteView,
)

urlpatterns = [
    path('dashboard/', CoordinatorDashboardView.as_view(), name='coordinator-dashboard'),
    path('tasks/', CoordinatorTaskListView.as_view(), name='coordinator-task-list'),
    path('tasks/create/', CoordinatorTaskCreateView.as_view(), name='coordinator-task-create'),
    path('tasks/<int:task_id>/assign/', CoordinatorTaskAssignView.as_view(), name='coordinator-task-assign'),
    path('tasks/<int:task_id>/escalate/', CoordinatorTaskEscalateView.as_view(), name='coordinator-task-escalate'),
    path('tasks/<int:task_id>/complete/', CoordinatorTaskCompleteView.as_view(), name='coordinator-task-complete'),
]
