"""
CareLink Kerala — Phase 15.5 HL7 FHIR R4 Schema & LOINC Validation Test Suite
Tests:
1. FHIR Patient Resource Schema Validation
2. FHIR Vital Signs Observation with Standard LOINC Coding
3. FHIR MedicationStatement Resource Schema
4. FHIR Bundle Collection Integrity
"""
from django.test import TestCase
from apps.organizations.models import Organization
from apps.patients.models import Patient, VitalsReading, MedicationPlan
from apps.patients.fhir_adapters import (
    FHIRPatientAdapter, FHIRObservationAdapter, FHIRMedicationStatementAdapter, FHIRBundleBuilder
)


class FHIRResourceValidationTests(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(name="Kottayam Palliative Care Hospice", district="Kottayam")

        self.patient = Patient.objects.create(
            organization=self.org,
            patient_id_code="CK-PAT-KTM-001",
            name="Achuthan Namboothiri",
            age=76,
            gender="Male",
            district="Kottayam",
            ward="Pala Ward 4",
            address="Illam, Pala Road",
            phone="9847077777",
            diagnosis="Carcinoma of Colon with Peritoneal Spread",
            risk_level="High Risk"
        )

        self.vitals = VitalsReading.objects.create(
            patient=self.patient,
            bp="138/86",
            pulse=84,
            spo2=96,
            temperature=98.6,
            pain_scale=5,
            respiratory_rate=18,
            recorded_by="nurse_renuka"
        )

        self.med_plan = MedicationPlan.objects.create(
            patient=self.patient,
            medicine_name="Tramadol Hydrochloride 50mg",
            dosage="50mg",
            route="Oral",
            frequency="Twice daily after meals",
            prescribed_by_doctor="Dr. Thomas Chacko"
        )

    def test_01_fhir_patient_resource_schema(self):
        """FHIR Patient resource must contain valid FHIR R4 structure and identifier systems."""
        fhir_patient = FHIRPatientAdapter.to_fhir(self.patient)

        self.assertEqual(fhir_patient["resourceType"], "Patient")
        self.assertEqual(fhir_patient["id"], f"pat-{self.patient.id}")
        self.assertTrue(fhir_patient["active"])
        self.assertEqual(fhir_patient["gender"], "male")

        # Name structure
        self.assertEqual(fhir_patient["name"][0]["text"], "Achuthan Namboothiri")
        self.assertEqual(fhir_patient["name"][0]["use"], "official")

        # Telecom structure
        self.assertEqual(fhir_patient["telecom"][0]["system"], "phone")
        self.assertEqual(fhir_patient["telecom"][0]["value"], "9847077777")

        # Identifier structure
        identifier = fhir_patient["identifier"][0]
        self.assertEqual(identifier["system"], "https://carelinkkerala.org/fhir/patient-id")
        self.assertEqual(identifier["value"], "CK-PAT-KTM-001")

    def test_02_fhir_observation_loinc_coding_standards(self):
        """FHIR Observation must use official LOINC system http://loinc.org and UCUM units."""
        observations = FHIRObservationAdapter.to_fhir_observations(self.vitals)
        self.assertTrue(len(observations) >= 4)

        loinc_map = {
            "2708-6": "%",        # Oxygen saturation SpO2
            "8867-4": "/min",     # Heart rate
            "72514-3": "{score}", # Pain severity
            "85354-9": "mm[Hg]"   # Blood pressure panel
        }

        found_codes = set()
        for obs in observations:
            self.assertEqual(obs["resourceType"], "Observation")
            self.assertEqual(obs["status"], "final")
            self.assertEqual(obs["category"][0]["coding"][0]["code"], "vital-signs")

            code = obs["code"]["coding"][0]["code"]
            system = obs["code"]["coding"][0]["system"]
            self.assertEqual(system, "http://loinc.org")
            found_codes.add(code)

            if code in ["2708-6", "8867-4", "72514-3"]:
                expected_unit = loinc_map[code]
                self.assertEqual(obs["valueQuantity"]["unit"], expected_unit)

        self.assertIn("2708-6", found_codes)
        self.assertIn("8867-4", found_codes)
        self.assertIn("72514-3", found_codes)
        self.assertIn("85354-9", found_codes)

    def test_03_fhir_medication_statement_schema(self):
        """FHIR MedicationStatement must contain active status, medication name, and dosage."""
        med_statement = FHIRMedicationStatementAdapter.to_fhir(self.med_plan)

        self.assertEqual(med_statement["resourceType"], "MedicationStatement")
        self.assertEqual(med_statement["status"], "active")
        self.assertEqual(med_statement["medicationCodeableConcept"]["text"], "Tramadol Hydrochloride 50mg")
        self.assertIn("Twice daily", med_statement["dosage"][0]["text"])

    def test_04_fhir_bundle_collection_integrity(self):
        """FHIR Bundle builder aggregates all resources into a valid collection bundle."""
        bundle = FHIRBundleBuilder.build_patient_record_bundle(self.patient)

        self.assertEqual(bundle["resourceType"], "Bundle")
        self.assertEqual(bundle["type"], "collection")
        self.assertGreaterEqual(bundle["total"], 5)  # Patient + 4 Observations + Med Statement

        # Verify entry fullUrls
        full_urls = [entry["fullUrl"] for entry in bundle["entry"]]
        self.assertTrue(any(f"Patient/pat-{self.patient.id}" in url for url in full_urls))
        self.assertTrue(any(f"Observation/obs-spo2-{self.vitals.id}" in url for url in full_urls))
