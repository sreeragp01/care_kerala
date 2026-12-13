from django.db import models
from django.conf import settings
from apps.patients.models import Patient


class CDSReviewStatus(models.TextChoices):
    PENDING_REVIEW = 'PENDING_REVIEW', 'Pending Clinician Review'
    ACCEPTED = 'ACCEPTED', 'Accepted by Clinician'
    OVERRIDDEN = 'OVERRIDDEN', 'Overridden by Clinician'
    REJECTED = 'REJECTED', 'Rejected by Clinician'


class ClinicalDecisionSupportLog(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='cds_logs')
    vitals_snapshot = models.JSONField(default=dict)
    symptoms_reported = models.TextField(blank=True, default='')
    rules_triggered = models.JSONField(default=list)
    calculated_news2_score = models.IntegerField(default=0)
    risk_score = models.IntegerField(default=0)  # 0 to 100
    ai_interpretation = models.TextField()
    uncertainty_score = models.DecimalField(max_digits=4, decimal_places=2, default=0.10)
    protocol_reference = models.CharField(max_length=255, default='WHO Guidelines for the Pharmacological and Radiotherapeutic Management of Cancer Pain (2019)')
    action_recommendations = models.JSONField(default=list)
    review_status = models.CharField(max_length=30, choices=CDSReviewStatus.choices, default=CDSReviewStatus.PENDING_REVIEW)
    reviewing_clinician = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_cds_logs')
    clinician_action_taken = models.TextField(blank=True, default='')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"CDS #{self.id} for {self.patient.name} (Risk: {self.risk_score}%, {self.review_status})"
