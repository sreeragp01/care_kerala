import hashlib
from django.contrib.auth.models import AbstractUser
from django.db import models
from apps.organizations.models import Organization

class ActorCategory(models.TextChoices):
    HUMAN_USER = 'HUMAN_USER', 'Human Operational User'
    SERVICE_PRINCIPAL = 'SERVICE_PRINCIPAL', 'System Service Principal'
    EXTERNAL_ACTOR = 'EXTERNAL_ACTOR', 'External Integration Gateway'


class ServicePrincipal(models.TextChoices):
    SERVICE_CDS_ENGINE = 'SERVICE_CDS_ENGINE', 'Clinical Decision Support Engine'
    SERVICE_SYSTEM_INTEROP = 'SERVICE_SYSTEM_INTEROP', 'FHIR R4 / ABDM Interop Service'
    SERVICE_SYSTEM_SRE = 'SERVICE_SYSTEM_SRE', 'SRE Health & Telemetry Worker'
    SERVICE_EMERGENCY_DISPATCH = 'SERVICE_EMERGENCY_DISPATCH', 'Emergency Fleet Dispatcher'
    SERVICE_SECURITY_AUDIT = 'SERVICE_SECURITY_AUDIT', 'Cryptographic WORM Audit Service'


class ExternalActor(models.TextChoices):
    ABDM_GATEWAY = 'ABDM_GATEWAY', 'Ayushman Bharat Digital Mission'
    FHIR_CONSUMER = 'FHIR_CONSUMER', 'External Hospital / EMR Consumer'
    NOTIFICATION_GATEWAY = 'NOTIFICATION_GATEWAY', 'FCM / SMS Gateway'
    GEOCODING_SERVICE = 'GEOCODING_SERVICE', 'Kerala Maps & Geocoding Service'


class UserRole(models.TextChoices):
    # Platform / Governance Authority
    SUPER_ADMIN = 'SUPER_ADMIN', 'CareLink Super Admin'
    PLATFORM_ADMIN = 'PLATFORM_ADMIN', 'CareLink Platform Admin'
    SECURITY_ADMIN = 'SECURITY_ADMIN', 'Security Administrator'
    INTEGRATION_ADMIN = 'INTEGRATION_ADMIN', 'Integration Administrator'
    
    # Tenant / Operational Administration
    ORGANIZATION_OWNER = 'ORGANIZATION_OWNER', 'Hospital / Organization Owner'
    ORG_ADMIN = 'ORG_ADMIN', 'Hospital / Organization Admin'
    CARE_COORDINATOR = 'CARE_COORDINATOR', 'Care Coordinator'
    COMPLIANCE_OFFICER = 'COMPLIANCE_OFFICER', 'Compliance / Audit Officer'
    MODERATOR = 'MODERATOR', 'Healthcare Content Moderator'
    RECEPTION = 'RECEPTION', 'Reception & Desk Staff'
    ACCOUNTANT = 'ACCOUNTANT', 'Accountant'
    
    # Clinical & Allied Care
    DOCTOR = 'DOCTOR', 'Doctor / Specialist'
    NURSE = 'NURSE', 'Community / Clinical Nurse'
    PHARMACIST = 'PHARMACIST', 'Pharmacist'
    AMBULANCE_DRIVER = 'AMBULANCE_DRIVER', 'Ambulance Driver'
    VOLUNTEER = 'VOLUNTEER', 'Volunteer'
    
    # End Users & Community
    PATIENT = 'PATIENT', 'Patient'
    FAMILY_MEMBER = 'FAMILY_MEMBER', 'Family Member'
    BLOOD_DONOR = 'BLOOD_DONOR', 'Blood Donor'


class User(AbstractUser):
    actor_category = models.CharField(max_length=50, choices=ActorCategory.choices, default=ActorCategory.HUMAN_USER)
    role = models.CharField(max_length=50, choices=UserRole.choices, default=UserRole.NURSE)
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name='users')
    phone = models.CharField(max_length=20, blank=True)
    district = models.CharField(max_length=100, default='Kozhikode')
    
    # Governance & Operational Attributes
    is_suspended = models.BooleanField(default=False)
    department = models.CharField(max_length=100, blank=True, default='')
    service_area = models.CharField(max_length=150, blank=True, default='')
    medical_council_reg_no = models.CharField(max_length=100, blank=True, default='')

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class DenialSeverity(models.TextChoices):
    LOW = 'LOW', 'Low Severity'
    MEDIUM = 'MEDIUM', 'Medium Severity'
    HIGH = 'HIGH', 'High Severity'
    CRITICAL = 'CRITICAL', 'Critical Security Violation'


class AuthorizationDenialAudit(models.Model):
    """
    Tamper-evident audit stream specifically capturing high-risk authorization denials
    (e.g., cross-tenant IDOR, privilege escalation attempts, unauthorized clinical modifications).
    """
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='authorization_denials')
    user_role = models.CharField(max_length=50, blank=True, default='')
    attempted_action = models.CharField(max_length=100)
    target_resource_type = models.CharField(max_length=100)
    target_resource_id = models.CharField(max_length=100, blank=True, default='')
    severity = models.CharField(max_length=20, choices=DenialSeverity.choices, default=DenialSeverity.LOW)
    denial_reason = models.TextField()
    tenant_org_id = models.IntegerField(null=True, blank=True)
    target_org_id = models.IntegerField(null=True, blank=True)
    ip_address = models.CharField(max_length=50, blank=True, default='')
    timestamp = models.DateTimeField(auto_now_add=True)
    integrity_hash = models.CharField(max_length=64, blank=True, default='')

    class Meta:
        ordering = ['-timestamp']

    def save(self, *args, **kwargs):
        payload = f"{self.user_role}|{self.attempted_action}|{self.target_resource_type}|{self.target_resource_id}|{self.severity}|{self.denial_reason}|{self.tenant_org_id}|{self.target_org_id}"
        self.integrity_hash = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.severity}] [{self.timestamp.strftime('%Y-%m-%d %H:%M')}] DENIED {self.attempted_action} on {self.target_resource_type} by {self.user_role} ({self.denial_reason})"


class UserDevice(models.Model):
    """
    Physical device identity, trust state, and session binding for clinical & field operations.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='registered_devices')
    device_id = models.CharField(max_length=128, db_index=True)
    device_model = models.CharField(max_length=100, blank=True, default='Unknown Device')
    os_name = models.CharField(max_length=50, blank=True, default='')
    os_version = models.CharField(max_length=50, blank=True, default='')
    app_version = models.CharField(max_length=50, blank=True, default='2.0.0')
    push_token = models.CharField(max_length=255, blank=True, default='')
    is_trusted = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)
    last_ip = models.CharField(max_length=50, blank=True, default='')
    last_seen_at = models.DateTimeField(auto_now=True)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'device_id')
        ordering = ['-last_seen_at']

    def __str__(self):
        status_label = "Blocked" if self.is_blocked else ("Trusted" if self.is_trusted else "Pending MFA")
        return f"{self.user.username}'s {self.device_model} ({status_label})"


class SecurityEventType(models.TextChoices):
    DEVICE_REGISTERED = 'DEVICE_REGISTERED', 'New Device Registered'
    DEVICE_TRUSTED = 'DEVICE_TRUSTED', 'Device Marked Trusted'
    DEVICE_REVOKED = 'DEVICE_REVOKED', 'Device Revoked / Blocked'
    MFA_CHALLENGE = 'MFA_CHALLENGE', 'MFA OTP Challenge Issued'
    MFA_VERIFIED = 'MFA_VERIFIED', 'MFA OTP Successfully Verified'
    SUSPICIOUS_LOGIN_ATTEMPT = 'SUSPICIOUS_LOGIN_ATTEMPT', 'Suspicious Login Attempt Detected'
    ACCOUNT_LOCKED = 'ACCOUNT_LOCKED', 'Account Temporarily Locked (Brute Force)'
    ROLE_SESSION_INVALIDATION = 'ROLE_SESSION_INVALIDATION', 'Sessions Invalidated due to Role Change'


class SecurityEventAudit(models.Model):
    """
    Cryptographically sealed audit trail of all authentication and device lifecycle events.
    """
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='security_events')
    user_role = models.CharField(max_length=50, blank=True, default='')
    event_type = models.CharField(max_length=50, choices=SecurityEventType.choices)
    device_id = models.CharField(max_length=128, blank=True, default='')
    ip_address = models.CharField(max_length=50, blank=True, default='')
    details = models.TextField(blank=True, default='')
    timestamp = models.DateTimeField(auto_now_add=True)
    integrity_hash = models.CharField(max_length=64, blank=True, default='')

    class Meta:
        ordering = ['-timestamp']

    def save(self, *args, **kwargs):
        payload = f"{self.user_id}|{self.user_role}|{self.event_type}|{self.device_id}|{self.ip_address}|{self.details}"
        self.integrity_hash = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.event_type}] for {self.user} at {self.timestamp.strftime('%Y-%m-%d %H:%M')}"


class ServicePrincipalToken(models.Model):
    """
    Dedicated mutual service-to-service cryptographic token identity for background workers,
    CDS engines, interoperability pipelines, and external gateways.
    """
    principal_name = models.CharField(max_length=50, choices=ServicePrincipal.choices, unique=True)
    token_hash = models.CharField(max_length=64, db_index=True)
    allowed_scopes = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    last_rotated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Principal: {self.principal_name} (Active: {self.is_active})"

