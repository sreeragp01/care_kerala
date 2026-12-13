from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.organizations.models import Organization
from apps.patients.models import Patient

class IncidentPriority(models.TextChoices):
    CRITICAL = 'CRITICAL', 'Critical - Immediate Life Threat'
    HIGH = 'HIGH', 'High - Severe Distress'
    MEDIUM = 'MEDIUM', 'Medium - Urgent Non-Immediate'
    LOW = 'LOW', 'Low - Routine Emergency Care'

class IncidentType(models.TextChoices):
    CARDIAC_ARREST = 'CARDIAC_ARREST', 'Cardiac Arrest / Heart Emergency'
    RESPIRATORY_DISTRESS = 'RESPIRATORY_DISTRESS', 'Acute Respiratory Distress'
    FALL_TRAUMA = 'FALL_TRAUMA', 'Fall Trauma / Fracture'
    PALLIATIVE_CRISIS = 'PALLIATIVE_CRISIS', 'Palliative Pain / Symptom Crisis'
    MEDICATION_OVERDOSE = 'MEDICATION_OVERDOSE', 'Medication Toxicity / Overdose'
    DISASTER_FLOOD = 'DISASTER_FLOOD', 'Disaster / Flood / Landslide Trapped'
    GENERAL_SOS = 'GENERAL_SOS', 'General Emergency SOS'

class IncidentStatus(models.TextChoices):
    OPEN = 'OPEN', 'Open / Triage Pending'
    DISPATCHED = 'DISPATCHED', 'Responders Dispatched'
    ON_SCENE = 'ON_SCENE', 'Responders On Scene'
    TRANSPORTING = 'TRANSPORTING', 'Patient Transport in Progress'
    RESOLVED = 'RESOLVED', 'Resolved / Closed'
    CANCELLED = 'CANCELLED', 'Cancelled'

class EmergencyIncident(models.Model):
    """
    Emergency Incidents and SOS Triggers for field dispatch and disaster response.
    """
    patient = models.ForeignKey(Patient, on_delete=models.SET_NULL, null=True, blank=True, related_name='emergency_incidents')
    caller_name = models.CharField(max_length=200)
    caller_phone = models.CharField(max_length=20)
    incident_type = models.CharField(max_length=50, choices=IncidentType.choices, default=IncidentType.GENERAL_SOS)
    priority = models.CharField(max_length=20, choices=IncidentPriority.choices, default=IncidentPriority.CRITICAL)
    status = models.CharField(max_length=20, choices=IncidentStatus.choices, default=IncidentStatus.OPEN)
    
    latitude = models.DecimalField(max_digits=9, decimal_places=6, default=9.9816)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, default=76.2999)
    location_address = models.CharField(max_length=500, blank=True, default='')
    district = models.CharField(max_length=100, default='Ernakulam')
    
    triage_notes = models.TextField(blank=True, default='')
    resolution_summary = models.TextField(blank=True, default='')
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reported_incidents')
    assigned_coordinator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='coordinated_incidents')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'priority']),
            models.Index(fields=['district', 'status']),
        ]

    def __str__(self):
        return f"Incident #{self.id} [{self.priority}] - {self.caller_name} ({self.status})"


class AmbulanceStatus(models.TextChoices):
    AVAILABLE = 'AVAILABLE', 'Available for Dispatch'
    DISPATCHED = 'DISPATCHED', 'Dispatched to Incident'
    ON_SCENE = 'ON_SCENE', 'On Scene'
    TRANSPORTING = 'TRANSPORTING', 'Transporting Patient'
    MAINTENANCE = 'MAINTENANCE', 'Out of Service / Maintenance'
    OFFLINE = 'OFFLINE', 'Offline / Off Duty'

class AmbulanceLocation(models.Model):
    """
    Real-time telemetry and fleet management for CareLink emergency ambulances.
    """
    vehicle_number = models.CharField(max_length=50, unique=True)
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name='ambulances')
    driver_name = models.CharField(max_length=200)
    driver_phone = models.CharField(max_length=20)
    equipment_level = models.CharField(max_length=50, default='ALS') # BLS, ALS, PALLIATIVE_MOBILE_ICU
    status = models.CharField(max_length=30, choices=AmbulanceStatus.choices, default=AmbulanceStatus.AVAILABLE)
    
    current_latitude = models.DecimalField(max_digits=9, decimal_places=6, default=9.9816)
    current_longitude = models.DecimalField(max_digits=9, decimal_places=6, default=76.2999)
    heading = models.FloatField(default=0.0)
    speed_kmh = models.FloatField(default=0.0)
    
    last_heartbeat_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['vehicle_number']

    def __str__(self):
        return f"Ambulance {self.vehicle_number} ({self.status})"


class IncidentDispatch(models.Model):
    """
    Tracking of dispatch events linking incidents to responders and ambulance fleets.
    """
    incident = models.ForeignKey(EmergencyIncident, on_delete=models.CASCADE, related_name='dispatches')
    ambulance = models.ForeignKey(AmbulanceLocation, on_delete=models.SET_NULL, null=True, blank=True, related_name='dispatches')
    responder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='emergency_dispatches')
    dispatched_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='dispatched_operations')
    
    dispatch_status = models.CharField(max_length=30, choices=IncidentStatus.choices, default=IncidentStatus.DISPATCHED)
    eta_minutes = models.IntegerField(default=15)
    notes = models.TextField(blank=True, default='')
    
    dispatched_at = models.DateTimeField(default=timezone.now)
    arrived_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-dispatched_at']

    def __str__(self):
        return f"Dispatch for Incident #{self.incident_id} -> {self.ambulance or self.responder}"
