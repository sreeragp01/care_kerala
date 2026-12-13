from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    CustomTokenObtainPairView,
    UserProfileView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
    StaffRegistrationView,
    TestEmailView,
    SendPhoneOtpView,
    VerifyPhoneOtpView,
)
from .device_views import (
    DeviceLoginView,
    DeviceMFAVerifyView,
    DeviceListView,
    DeviceRevokeView,
    SecurityEventAuditListView,
)

urlpatterns = [
    path('login/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('profile/', UserProfileView.as_view(), name='user_profile'),
    path('password-reset/request/', PasswordResetRequestView.as_view(), name='password_reset_request'),
    path('password-reset/confirm/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('phone-otp/send/', SendPhoneOtpView.as_view(), name='phone_otp_send'),
    path('phone-otp/verify/', VerifyPhoneOtpView.as_view(), name='phone_otp_verify'),
    path('device-login/', DeviceLoginView.as_view(), name='device_login'),
    path('device/login/', DeviceLoginView.as_view(), name='device_login_alias'),
    path('device-mfa/verify/', DeviceMFAVerifyView.as_view(), name='device_mfa_verify'),
    path('device/mfa-verify/', DeviceMFAVerifyView.as_view(), name='device_mfa_verify_alias'),
    path('devices/', DeviceListView.as_view(), name='user_devices_list'),
    path('devices/<int:device_id>/revoke/', DeviceRevokeView.as_view(), name='user_device_revoke'),
    path('security-events/', SecurityEventAuditListView.as_view(), name='security_events_list'),
]


