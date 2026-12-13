"""
CareLink Kerala — Clinical Decision Support (CDS) & AI Safety Layer
Combines deterministic clinical safety rule engines (NEWS2 + WHO 3-step analgesic ladder)
with structured AI interpretation, uncertainty estimation, protocol citations, and clinician sign-off workflows.
"""
from typing import Dict, Any, List, Tuple
from django.db import models
from django.utils import timezone
from django.conf import settings
from apps.patients.models import Patient, VitalsReading, ProblemList, CareTask, CareTaskStatus
from apps.ai_services.models import ClinicalDecisionSupportLog, CDSReviewStatus

SAFETY_DISCLAIMER = "AI-Assisted Decision Support is intended exclusively for clinician guidance and does not replace qualified medical examination or autonomous clinical decision making."


class ClinicalDecisionSupportEngine:
    """Deterministic Safety Rule Evaluator + Clinical Decision Support generator."""

    @classmethod
    def evaluate(cls, patient: Patient, symptoms: str = '', vitals: VitalsReading = None) -> Dict[str, Any]:
        rules_triggered = []
        news2_points = 0
        actions = []
        protocol = "WHO Palliative Care Guidelines (2019) & IAPC Clinical Protocols"

        if not vitals:
            vitals = patient.vitals_history.order_by('-recorded_at').first()

        vitals_data = {}
        if vitals:
            vitals_data = {
                'bp': vitals.bp,
                'pulse': vitals.pulse,
                'spo2': vitals.spo2,
                'temperature': float(vitals.temperature) if vitals.temperature else 98.6,
                'pain_scale': vitals.pain_scale,
                'respiratory_rate': getattr(vitals, 'respiratory_rate', 18),
                'blood_sugar': getattr(vitals, 'blood_sugar', None)
            }

            # 1. SpO2 Hypoxia Evaluation
            if vitals.spo2 and vitals.spo2 < 88:
                rules_triggered.append("CRITICAL_HYPOXIA: SpO2 < 88% represents severe respiratory compromise.")
                news2_points += 3
                actions.append("Initiate oxygen therapy if indicated and alert consulting physician immediately.")
            elif vitals.spo2 and vitals.spo2 <= 92:
                rules_triggered.append("MODERATE_HYPOXIA: SpO2 between 88-92%.")
                news2_points += 2
                actions.append("Re-evaluate respiratory rate and patient positioning (elevate head of bed).")

            # 2. Blood Pressure Evaluation
            if vitals.bp and '/' in vitals.bp:
                try:
                    sys_bp = int(vitals.bp.split('/')[0].strip())
                    dia_bp = int(vitals.bp.split('/')[1].strip())
                    if sys_bp >= 180 or dia_bp >= 110:
                        rules_triggered.append(f"HYPERTENSIVE_CRISIS: BP {vitals.bp} mmHg exceeds stage 2 threshold.")
                        news2_points += 3
                        actions.append("Perform neurological check and consult doctor for antihypertensive adjustment.")
                    elif sys_bp <= 90:
                        rules_triggered.append(f"HYPOTENSION_ALERT: Systolic BP {sys_bp} mmHg indicates possible shock/dehydration.")
                        news2_points += 3
                        actions.append("Check hydration status, capillary refill, and review diuretic/antihypertensive dosage.")
                except Exception:
                    pass

            # 3. Pain Scale Evaluation (WHO 3-Step Analgesic Ladder)
            if vitals.pain_scale >= 7:
                rules_triggered.append(f"SEVERE_PAIN_CRISIS: Pain score {vitals.pain_scale}/10 indicates breakthrough/uncontrolled pain.")
                actions.append("Evaluate for breakthrough opioid titration (WHO Step 3) and verify last analgesic dose time.")
                protocol = "WHO 3-Step Analgesic Ladder & Palliative Pain Titration Guidelines"
            elif vitals.pain_scale >= 4:
                rules_triggered.append(f"MODERATE_PAIN: Pain score {vitals.pain_scale}/10 requires step-2 weak opioid/adjuvant review.")
                actions.append("Review adherence to scheduled analgesics and consider adding adjuvant (NSAID / Neuropathic agent).")

            # 4. Heart Rate Evaluation
            if vitals.pulse and (vitals.pulse > 120 or vitals.pulse < 50):
                rules_triggered.append(f"HEART_RATE_ABNORMALITY: Pulse {vitals.pulse} bpm outside safe bounds (50-120).")
                news2_points += 2
                actions.append("Check rhythm regularity and review beta-blocker/digoxin administration.")

        # Symptom red-flags check
        symptoms_lower = symptoms.lower()
        if any(k in symptoms_lower for k in ['breathless', 'dyspnea', 'chest pain', 'unresponsive', 'seizure', 'hemoptysis']):
            rules_triggered.append("RED_FLAG_SYMPTOM: High-urgency symptom keyword detected in clinical notes.")
            news2_points += 3
            actions.append("Immediate clinician review required for acute palliative symptom escalation.")

        # Calculate normalized risk score (0 - 100)
        risk_score = min(100, int((news2_points / 8.0) * 100))
        if vitals and vitals.pain_scale >= 8:
            risk_score = max(risk_score, 75)

        # AI Interpretation synthesis
        tier_str = getattr(patient, 'category_tier', 'Palliative Care')
        if risk_score >= 70:
            interpretation = f"High-risk clinical alert for {patient.name} ({tier_str}). Critical vitals/symptoms require physician review. NEWS2 index indicates elevated acute deterioration risk."
        elif risk_score >= 40:
            interpretation = f"Moderate-risk palliative state for {patient.name}. Symptoms/vitals deviate from baseline, warranting nursing re-assessment and analgesic protocol review."
        else:
            interpretation = f"Stable palliative status for {patient.name}. Routine care plan adherence and scheduled home visit regimen recommended."

        # Uncertainty calculation: Higher when vitals are missing or contradictory
        uncertainty = 0.05 if vitals_data else 0.35

        # Create immutable CDS Log
        cds_log = ClinicalDecisionSupportLog.objects.create(
            patient=patient,
            vitals_snapshot=vitals_data,
            symptoms_reported=symptoms,
            rules_triggered=rules_triggered,
            calculated_news2_score=news2_points,
            risk_score=risk_score,
            ai_interpretation=interpretation,
            uncertainty_score=uncertainty,
            protocol_reference=protocol,
            action_recommendations=actions,
            review_status=CDSReviewStatus.PENDING_REVIEW
        )

        return {
            "cds_log_id": cds_log.id,
            "patient_id": patient.id,
            "patient_name": patient.name,
            "calculated_news2_score": news2_points,
            "risk_score": risk_score,
            "risk_tier": "HIGH" if risk_score >= 70 else ("MODERATE" if risk_score >= 40 else "LOW"),
            "ai_interpretation": interpretation,
            "uncertainty_score": float(uncertainty),
            "protocol_reference": protocol,
            "rules_triggered": rules_triggered,
            "action_recommendations": actions,
            "vitals_snapshot": vitals_data,
            "review_status": cds_log.review_status,
            "disclaimer": SAFETY_DISCLAIMER
        }

    @classmethod
    def evaluate_prescription_safety(cls, patient: Patient, candidate_medications: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Evaluates candidate medications against active problem list, recent vitals, and contraindications.
        """
        alerts = []
        requires_override_justification = False

        latest_vitals = patient.vitals_history.order_by('-recorded_at').first()
        active_problems = list(ProblemList.objects.filter(patient=patient, clinical_status='ACTIVE').values_list('condition_name', flat=True))

        for med in candidate_medications:
            med_name = (med.get('medicine_name') or med.get('name') or '').lower()
            
            # Opioid safety check in respiratory depression / low SpO2
            if any(op in med_name for op in ['morphine', 'fentanyl', 'oxycodone', 'tramadol']):
                if latest_vitals and latest_vitals.spo2 and latest_vitals.spo2 < 90:
                    alerts.append({
                        "level": "CRITICAL",
                        "code": "OPIOID_RESPIRATORY_DEPRESSION_RISK",
                        "message": f"Caution: Patient has SpO2 of {latest_vitals.spo2}%. Strong opioids may exacerbate respiratory depression. Require physician override reason."
                    })
                    requires_override_justification = True

            # NSAID check in renal failure or peptic ulcer
            if any(nsaid in med_name for nsaid in ['diclofenac', 'ibuprofen', 'naproxen', 'ketorolac']):
                for prob in active_problems:
                    if any(k in prob.lower() for k in ['kidney', 'renal', 'ulcer', 'gastric']):
                        alerts.append({
                            "level": "HIGH",
                            "code": "NSAID_RENAL_GASTRIC_CONTRAINDICATION",
                            "message": f"Caution: NSAID '{med_name}' contraindicated with active condition '{prob}'."
                        })
                        requires_override_justification = True

        return {
            "patient_id": patient.id,
            "candidate_medications_count": len(candidate_medications),
            "safety_alerts": alerts,
            "requires_override_justification": requires_override_justification,
            "safety_verdict": "FLAGGED_FOR_REVIEW" if alerts else "PASSED",
            "disclaimer": SAFETY_DISCLAIMER
        }

    @classmethod
    def predict_missed_visit_risk(cls, patient: Patient) -> Dict[str, Any]:
        """
        Predicts drop-out / missed-visit risk based on overdue CareTasks and visit frequency.
        """
        now = timezone.now()
        pending_tasks = CareTask.objects.filter(patient=patient, status__in=[CareTaskStatus.PENDING, CareTaskStatus.IN_PROGRESS])
        overdue_tasks_count = pending_tasks.filter(due_date__lt=now).count()

        risk_tier = "LOW"
        risk_probability = 0.15
        factors = []

        if overdue_tasks_count >= 3:
            risk_tier = "HIGH"
            risk_probability = 0.85
            factors.append(f"{overdue_tasks_count} overdue care tasks pending.")
        elif overdue_tasks_count >= 1:
            risk_tier = "MODERATE"
            risk_probability = 0.50
            factors.append(f"{overdue_tasks_count} overdue care task pending.")

        return {
            "patient_id": patient.id,
            "patient_name": patient.name,
            "missed_visit_risk_tier": risk_tier,
            "risk_probability": risk_probability,
            "overdue_tasks_count": overdue_tasks_count,
            "risk_factors": factors,
            "recommendation": "Schedule proactive volunteer check-in or nurse telephone follow-up." if risk_tier != "LOW" else "Routine care schedule maintained.",
            "disclaimer": SAFETY_DISCLAIMER
        }

    @classmethod
    def generate_longitudinal_clinical_summary(cls, patient: Patient) -> Dict[str, Any]:
        """
        Synthesizes longitudinal encounters, active diagnoses, vitals trends, and medication regimen.
        """
        diagnoses = list(ProblemList.objects.filter(patient=patient, clinical_status='ACTIVE').values('icd10_code', 'condition_name', 'severity'))
        recent_vitals = patient.vitals_history.order_by('-recorded_at').first()
        active_prescriptions = patient.prescriptions.filter(status='ACTIVE')
        encounters_count = patient.clinical_encounters.count()

        vitals_str = f"BP: {recent_vitals.bp}, Pulse: {recent_vitals.pulse} bpm, SpO2: {recent_vitals.spo2}%, Pain: {recent_vitals.pain_scale}/10" if recent_vitals else "No recent vitals recorded."

        summary_text = (
            f"Patient {patient.name}, Age {patient.age}, Gender {patient.gender}, District: {patient.district}.\n"
            f"Active Diagnoses ({len(diagnoses)}): {', '.join([d['condition_name'] for d in diagnoses]) or 'None recorded'}.\n"
            f"Latest Vitals: {vitals_str}.\n"
            f"Total Clinical Encounters on Record: {encounters_count}.\n"
            f"Active Signed Prescriptions: {active_prescriptions.count()}."
        )

        return {
            "patient_id": patient.id,
            "patient_name": patient.name,
            "synthesized_clinical_brief": summary_text,
            "active_diagnoses": diagnoses,
            "latest_vitals_summary": vitals_str,
            "total_encounters": encounters_count,
            "disclaimer": SAFETY_DISCLAIMER
        }
