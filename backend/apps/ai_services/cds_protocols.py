"""
CareLink Kerala — Clinical Protocol Registry & Medical Governance
Formally versions and documents all clinical decision support protocols.
"""
from typing import Dict, Any, Optional
from datetime import date


class ClinicalProtocolRegistry:
    """Central registry of clinically validated decision support protocols."""

    PROTOCOLS = {
        "NEWS2": {
            "protocol_code": "NEWS2",
            "name": "National Early Warning Score (NEWS2)",
            "version": "2.1",
            "effective_date": "2023-01-01",
            "governing_body": "Royal College of Physicians (RCP) & Ministry of Health Guidelines",
            "evidence_source": "Standardized assessment of acute illness severity & deterioration risk.",
            "scoring_thresholds": {
                "low_risk": "0 - 4 points (Ward routine monitoring)",
                "medium_risk": "5 - 6 points (Urgent clinical review by ward doctor)",
                "high_risk": ">= 7 points (Emergency escalation / ICU / On-call team)"
            }
        },
        "WHO_ANALGESIC_LADDER": {
            "protocol_code": "WHO_ANALGESIC_LADDER",
            "name": "WHO 3-Step Analgesic Ladder for Cancer & Palliative Pain",
            "version": "3.0-2019",
            "effective_date": "2019-06-15",
            "governing_body": "World Health Organization (WHO Guidelines for Palliative Pain)",
            "evidence_source": "Step 1: Non-opioid +/- Adjuvant; Step 2: Weak opioid +/- Non-opioid +/- Adjuvant; Step 3: Strong opioid (Morphine/Fentanyl) +/- Adjuvant.",
            "pain_thresholds": {
                "mild": "Score 1 - 3 (Paracetamol / NSAID)",
                "moderate": "Score 4 - 6 (Tramadol / Codeine)",
                "severe": "Score 7 - 10 (Oral / SC Morphine titration)"
            }
        },
        "IAPC_PALLIATIVE_DYSPNEA": {
            "protocol_code": "IAPC_PALLIATIVE_DYSPNEA",
            "name": "IAPC Palliative Breathlessness & Hypoxia Protocol",
            "version": "1.4",
            "effective_date": "2023-08-01",
            "governing_body": "Indian Association of Palliative Care (IAPC)",
            "evidence_source": "Positioning, low-dose opioids for dyspnea, oxygen therapy if SpO2 < 88% in non-COPD or SpO2 < 85% with distress.",
            "target_saturation": "88% - 92% in palliative home setting"
        }
    }

    @classmethod
    def get_protocol(cls, code: str) -> Optional[Dict[str, Any]]:
        return cls.PROTOCOLS.get(code)

    @classmethod
    def get_all_protocols(cls) -> Dict[str, Any]:
        return cls.PROTOCOLS
