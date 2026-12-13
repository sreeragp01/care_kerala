"""
CareLink Kerala — HL7 FHIR R4 & ABDM Interoperability Adapter Layer
Converts internal CareLink models to standard HL7 FHIR R4 JSON schemas.
"""
from typing import Dict, Any, List
from datetime import datetime
from apps.patients.models import Patient, VitalsReading, MedicationPlan, CarePlan


class FHIRPatientAdapter:
    """Transforms CareLink Patient model into HL7 FHIR R4 Patient Resource."""

    @staticmethod
    def to_fhir(patient: Patient) -> Dict[str, Any]:
        gender_map = {
            'male': 'male',
            'm': 'male',
            'female': 'female',
            'f': 'female',
            'other': 'other',
        }
        fhir_gender = gender_map.get(patient.gender.lower().strip(), 'unknown')

        return {
            "resourceType": "Patient",
            "id": f"carelink-pat-{patient.id}",
            "meta": {
                "profile": [
                    "https://nrces.in/ndhm/fhir/r4/StructureDefinition/Patient"
                ],
                "versionId": "1",
                "lastUpdated": patient.created_at.isoformat() if patient.created_at else datetime.utcnow().isoformat()
            },
            "identifier": [
                {
                    "type": {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                "code": "MR",
                                "display": "Medical Record Number"
                            }
                        ]
                    },
                    "system": "https://carelinkkerala.org/fhir/patients",
                    "value": patient.patient_id_code
                }
            ],
            "active": True,
            "name": [
                {
                    "use": "official",
                    "text": patient.name
                }
            ],
            "telecom": [
                {
                    "system": "phone",
                    "value": patient.phone,
                    "use": "mobile"
                }
            ],
            "gender": fhir_gender,
            "address": [
                {
                    "use": "home",
                    "type": "both",
                    "text": patient.address,
                    "district": patient.district,
                    "state": "Kerala",
                    "country": "India"
                }
            ],
            "contact": [
                {
                    "relationship": [
                        {
                            "coding": [
                                {
                                    "system": "http://terminology.hl7.org/CodeSystem/v2-0131",
                                    "code": "C",
                                    "display": "Emergency Contact"
                                }
                            ]
                        }
                    ],
                    "name": {
                        "text": patient.emergency_contact_name
                    },
                    "telecom": [
                        {
                            "system": "phone",
                            "value": patient.emergency_contact_phone,
                            "use": "mobile"
                        }
                    ]
                }
            ],
            "managingOrganization": {
                "reference": f"Organization/carelink-org-{patient.organization_id}",
                "display": getattr(patient.organization, 'name', 'CareLink Kerala Network')
            }
        }


class FHIRObservationAdapter:
    """Transforms CareLink VitalsReading into HL7 FHIR R4 Observation Resources with LOINC coding."""

    @staticmethod
    def to_fhir_observations(vitals: VitalsReading) -> List[Dict[str, Any]]:
        observations = []
        effective_time = vitals.recorded_at.isoformat() if vitals.recorded_at else datetime.utcnow().isoformat()
        patient_ref = f"Patient/carelink-pat-{vitals.patient_id}"

        # 1. Oxygen Saturation (SpO2) - LOINC 2708-6
        if vitals.spo2:
            observations.append({
                "resourceType": "Observation",
                "id": f"obs-spo2-{vitals.id}",
                "status": "final",
                "category": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "vital-signs",
                                "display": "Vital Signs"
                            }
                        ]
                    }
                ],
                "code": {
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": "2708-6",
                            "display": "Oxygen saturation in Arterial blood"
                        }
                    ],
                    "text": "Oxygen Saturation (SpO2)"
                },
                "subject": {"reference": patient_ref},
                "effectiveDateTime": effective_time,
                "valueQuantity": {
                    "value": vitals.spo2,
                    "unit": "%",
                    "system": "http://unitsofmeasure.org",
                    "code": "%"
                }
            })

        # 2. Heart Rate / Pulse - LOINC 8867-4
        if vitals.pulse:
            observations.append({
                "resourceType": "Observation",
                "id": f"obs-hr-{vitals.id}",
                "status": "final",
                "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
                "code": {
                    "coding": [{"system": "http://loinc.org", "code": "8867-4", "display": "Heart rate"}],
                    "text": "Pulse / Heart Rate"
                },
                "subject": {"reference": patient_ref},
                "effectiveDateTime": effective_time,
                "valueQuantity": {
                    "value": vitals.pulse,
                    "unit": "beats/minute",
                    "system": "http://unitsofmeasure.org",
                    "code": "/min"
                }
            })

        # 3. Blood Pressure - LOINC 85354-9 (Systolic + Diastolic Panel)
        if vitals.bp and '/' in vitals.bp:
            try:
                sys_str, dia_str = vitals.bp.split('/')
                systolic = int(sys_str.strip())
                diastolic = int(dia_str.strip())
                observations.append({
                    "resourceType": "Observation",
                    "id": f"obs-bp-{vitals.id}",
                    "status": "final",
                    "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
                    "code": {
                        "coding": [{"system": "http://loinc.org", "code": "85354-9", "display": "Blood pressure panel"}],
                        "text": "Blood Pressure"
                    },
                    "subject": {"reference": patient_ref},
                    "effectiveDateTime": effective_time,
                    "component": [
                        {
                            "code": {"coding": [{"system": "http://loinc.org", "code": "8480-6", "display": "Systolic blood pressure"}]},
                            "valueQuantity": {"value": systolic, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}
                        },
                        {
                            "code": {"coding": [{"system": "http://loinc.org", "code": "8462-4", "display": "Diastolic blood pressure"}]},
                            "valueQuantity": {"value": diastolic, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}
                        }
                    ]
                })
            except Exception:
                pass

        # 4. Pain Score - LOINC 72514-3
        observations.append({
            "resourceType": "Observation",
            "id": f"obs-pain-{vitals.id}",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
            "code": {
                "coding": [{"system": "http://loinc.org", "code": "72514-3", "display": "Pain severity - 0-10 verbal numeric rating score"}],
                "text": "Pain Score"
            },
            "subject": {"reference": patient_ref},
            "effectiveDateTime": effective_time,
            "valueQuantity": {
                "value": vitals.pain_scale,
                "unit": "score",
                "system": "http://unitsofmeasure.org",
                "code": "{score}"
            }
        })

        return observations


class FHIRMedicationStatementAdapter:
    """Transforms CareLink MedicationPlan into HL7 FHIR R4 MedicationStatement."""

    @staticmethod
    def to_fhir(plan: MedicationPlan) -> Dict[str, Any]:
        return {
            "resourceType": "MedicationStatement",
            "id": f"medstmt-{plan.id}",
            "status": "active" if plan.is_active else "stopped",
            "medicationCodeableConcept": {
                "text": f"{plan.medicine_name} {plan.dosage}"
            },
            "subject": {
                "reference": f"Patient/carelink-pat-{plan.patient_id}"
            },
            "effectivePeriod": {
                "start": plan.start_date.isoformat() if plan.start_date else None,
                "end": plan.end_date.isoformat() if plan.end_date else None
            },
            "dosage": [
                {
                    "text": f"{plan.dosage} {plan.route}, {plan.frequency}",
                    "route": {
                        "text": plan.route
                    }
                }
            ],
            "note": [
                {
                    "text": plan.instructions or "Prescribed under CareLink palliative regimen."
                }
            ]
        }


class FHIRConditionAdapter:
    """Transforms CareLink ProblemList into HL7 FHIR R4 Condition Resource."""

    @staticmethod
    def to_fhir(problem) -> Dict[str, Any]:
        return {
            "resourceType": "Condition",
            "id": f"cond-{problem.id}",
            "clinicalStatus": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "code": "active" if problem.clinical_status == "ACTIVE" else "resolved",
                        "display": problem.clinical_status
                    }
                ]
            },
            "verificationStatus": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                        "code": "confirmed",
                        "display": "Confirmed"
                    }
                ]
            },
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                            "code": "problem-list-item",
                            "display": "Problem List Item"
                        }
                    ]
                }
            ],
            "severity": {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "24484000",
                        "display": problem.severity
                    }
                ]
            },
            "code": {
                "coding": [
                    {
                        "system": "http://hl7.org/fhir/sid/icd-10",
                        "code": problem.icd10_code,
                        "display": problem.condition_name
                    }
                ],
                "text": problem.condition_name
            },
            "subject": {
                "reference": f"Patient/carelink-pat-{problem.patient_id}"
            },
            "recordedDate": problem.diagnosed_at.isoformat() if problem.diagnosed_at else None,
            "recorder": {
                "display": problem.diagnosed_by_doctor.username if problem.diagnosed_by_doctor else "Doctor"
            }
        }


class FHIREncounterAdapter:
    """Transforms CareLink ClinicalEncounter into HL7 FHIR R4 Encounter Resource."""

    @staticmethod
    def to_fhir(encounter) -> Dict[str, Any]:
        return {
            "resourceType": "Encounter",
            "id": f"enc-{encounter.id}",
            "status": "finished" if encounter.encounter_status == "COMPLETED" else "in-progress",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "HH",
                "display": "Home Health / Palliative Field Visit"
            },
            "type": [
                {
                    "coding": [
                        {
                            "system": "http://snomed.info/sct",
                            "code": "439708006",
                            "display": encounter.encounter_type
                        }
                    ],
                    "text": encounter.encounter_type
                }
            ],
            "subject": {
                "reference": f"Patient/carelink-pat-{encounter.patient_id}"
            },
            "period": {
                "start": encounter.start_time.isoformat() if encounter.start_time else None,
                "end": encounter.end_time.isoformat() if encounter.end_time else None
            },
            "reasonCode": [
                {
                    "text": encounter.chief_complaint or "Routine Palliative Assessment"
                }
            ],
            "serviceProvider": {
                "reference": f"Organization/carelink-org-{encounter.organization_id}",
                "display": encounter.organization.name if encounter.organization else "CareLink Kerala"
            }
        }


class FHIRMedicationRequestAdapter:
    """Transforms CareLink Prescription into HL7 FHIR R4 MedicationRequest Resource."""

    @staticmethod
    def to_fhir(rx) -> Dict[str, Any]:
        med_summary = "Prescribed Medication"
        dosage_instr = "As directed by physician"
        if rx.medications and isinstance(rx.medications, list) and len(rx.medications) > 0:
            first_med = rx.medications[0]
            name = first_med.get('name', first_med.get('medicine_name', 'Medication'))
            dosage = first_med.get('dosage', '')
            freq = first_med.get('frequency', '')
            route = first_med.get('route', 'ORAL')
            instructions = first_med.get('instructions', '')
            med_summary = f"{name} {dosage}".strip()
            dosage_instr = f"{dosage} {freq} via {route}. Instructions: {instructions}".strip()

        return {
            "resourceType": "MedicationRequest",
            "id": f"medreq-{rx.id}",
            "status": "active" if rx.status in ["ACTIVE", "DISPENSED"] else "completed",
            "intent": "order",
            "medicationCodeableConcept": {
                "text": med_summary
            },
            "subject": {
                "reference": f"Patient/carelink-pat-{rx.patient_id}"
            },
            "authoredOn": rx.created_at.isoformat() if hasattr(rx, 'created_at') and rx.created_at else None,
            "requester": {
                "reference": f"Practitioner/carelink-dr-{rx.doctor_id}",
                "display": rx.doctor.username if rx.doctor else "Doctor"
            },
            "dosageInstruction": [
                {
                    "text": dosage_instr
                }
            ]
        }


class FHIRBundleBuilder:
    """Builds a complete HL7 FHIR R4 Document / Collection Bundle for e-Health Kerala / ABDM."""

    @classmethod
    def build_patient_record_bundle(cls, patient: Patient) -> Dict[str, Any]:
        entries = []

        # 1. Patient Resource
        patient_fhir = FHIRPatientAdapter.to_fhir(patient)
        entries.append({
            "fullUrl": f"https://carelinkkerala.org/fhir/Patient/{patient_fhir['id']}",
            "resource": patient_fhir
        })

        # 2. Vitals Observations
        for vitals in patient.vitals_history.all().order_by('-recorded_at')[:10]:
            for obs in FHIRObservationAdapter.to_fhir_observations(vitals):
                entries.append({
                    "fullUrl": f"https://carelinkkerala.org/fhir/Observation/{obs['id']}",
                    "resource": obs
                })

        # 3. Medications (MedicationPlan)
        for med in patient.medication_plans.filter(is_active=True):
            med_fhir = FHIRMedicationStatementAdapter.to_fhir(med)
            entries.append({
                "fullUrl": f"https://carelinkkerala.org/fhir/MedicationStatement/{med_fhir['id']}",
                "resource": med_fhir
            })

        # 4. Conditions / Problem List
        for prob in patient.problem_list.all():
            cond_fhir = FHIRConditionAdapter.to_fhir(prob)
            entries.append({
                "fullUrl": f"https://carelinkkerala.org/fhir/Condition/{cond_fhir['id']}",
                "resource": cond_fhir
            })

        # 5. Clinical Encounters
        for enc in patient.clinical_encounters.all()[:10]:
            enc_fhir = FHIREncounterAdapter.to_fhir(enc)
            entries.append({
                "fullUrl": f"https://carelinkkerala.org/fhir/Encounter/{enc_fhir['id']}",
                "resource": enc_fhir
            })

        # 6. Prescriptions (MedicationRequest)
        for rx in patient.prescriptions.all()[:10]:
            rx_fhir = FHIRMedicationRequestAdapter.to_fhir(rx)
            entries.append({
                "fullUrl": f"https://carelinkkerala.org/fhir/MedicationRequest/{rx_fhir['id']}",
                "resource": rx_fhir
            })

        return {
            "resourceType": "Bundle",
            "id": f"bundle-patient-{patient.id}",
            "type": "collection",
            "timestamp": datetime.utcnow().isoformat(),
            "total": len(entries),
            "entry": entries
        }

