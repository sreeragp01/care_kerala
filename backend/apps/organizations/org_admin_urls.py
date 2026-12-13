from django.urls import path
from .org_admin_views import (
    OrgAdminDashboardView,
    OrgAdminStaffListView,
    OrgAdminStaffCreateView,
    OrgAdminStaffUpdateView,
    OrgAdminOperationalReportView,
)

urlpatterns = [
    path('dashboard/', OrgAdminDashboardView.as_view(), name='org-admin-dashboard'),
    path('staff/', OrgAdminStaffListView.as_view(), name='org-admin-staff-list'),
    path('staff/create/', OrgAdminStaffCreateView.as_view(), name='org-admin-staff-create'),
    path('staff/<int:user_id>/update/', OrgAdminStaffUpdateView.as_view(), name='org-admin-staff-update'),
    path('reports/operational/', OrgAdminOperationalReportView.as_view(), name='org-admin-operational-report'),
]
