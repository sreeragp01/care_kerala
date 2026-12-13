# CareLink Kerala — Governance & Data Model Specification
**Version**: 2.0 (Phase 16A.0 Frozen Specification)  
**Status**: ACTIVE / FROZEN  

---

## 1. Role & Authority Architecture

CareLink Kerala enforces a 3-tier functional authority hierarchy:
1. **Platform / Governance Authority** (Global platform administration & security)
2. **Tenant / Operational Administration** (Hospital / Palliative Unit administration)
3. **Clinical & Care Delivery Authority** (Licensed clinicians, nurses, pharmacists, and allied field care)

### Role Catalog

| Domain | Role Code | Display Name | Scope / Authority |
|---|---|---|---|
| **Platform** | `SUPER_ADMIN` | CareLink Super Admin | System emergency break-glass, tenant lifecycle, DR, system health |
| **Platform** | `PLATFORM_ADMIN` | Platform Admin | Organization onboarding, district management, feature flags |
| **Platform** | `SECURITY_ADMIN` | Security Admin | Cryptographic key rotation, access policies, audit stream oversight |
| **Platform** | `INTEGRATION_ADMIN` | Integration Admin | ABDM / FHIR gateways, SMS/FCM connectors, external webhooks |
| **Tenant** | `ORGANIZATION_OWNER` | Hospital / Trust Owner | Institutional ownership, escrow & legal accounts |
| **Tenant** | `ORG_ADMIN` | Organization Admin | Staff management, operational scheduling, equipment inventory |
| **Tenant** | `CARE_COORDINATOR` | Care Coordinator | Patient care journey, task allocation, visit tracking, care gap closure |
| **Tenant** | `COMPLIANCE_OFFICER` | Compliance & Audit Officer | Security event investigation, break-glass review, audit integrity verification |
| **Tenant** | `MODERATOR` | Healthcare Moderator | Community content & operational quality moderation |
| **Tenant** | `RECEPTION` | Reception & Desk Staff | Patient intake, registration, appointment check-in |
| **Tenant** | `ACCOUNTANT` | Accountant | Donation reconciliation, financial reporting |
| **Clinical** | `DOCTOR` | Doctor / Specialist | Clinical diagnoses, care plans, prescription signing, CDS review & override |
| **Clinical** | `NURSE` | Community / Clinical Nurse | Vitals recording, home visits, medication administration logs, care escalation |
| **Clinical** | `PHARMACIST` | Pharmacist | Pharmacy inventory, drug dispensing, batch & expiry audit |
| **Allied** | `AMBULANCE_DRIVER` | Ambulance Staff | Emergency dispatch, transport status, emergency resuscitation context |
| **Allied** | `VOLUNTEER` | Field Volunteer | Logistics delivery, patient transport assistance (NO clinical access) |
| **End User** | `PATIENT` | Patient | Self-records, consent management, care plan viewing |
| **End User** | `FAMILY_MEMBER` | Caregiver / Family | Delegated patient summary, vitals view, medication reminders |
| **End User** | `BLOOD_DONOR` | Blood Donor | Donor availability, blood request response |

---

## 2. Organization Lifecycle States

```text
       [PENDING] ────► [UNDER_REVIEW] ────► [ACTION_REQUIRED]
           │                  │                     │
           ▼                  ▼                     ▼
       [REJECTED]         [ACTIVE] ◄────────────────┘
                              │
                              ▼
                         [SUSPENDED] ────► [ACTIVE] (Reactivated)
                              │
                              ▼
                          [ARCHIVED]
```

- **`PENDING`**: Initial self-registration by health unit.
- **`UNDER_REVIEW`**: Document & accreditation verification by Platform Admin.
- **`ACTION_REQUIRED`**: Additional legal / accreditation proof requested.
- **`ACTIVE`**: Full operational status.
- **`REJECTED`**: Application declined.
- **`SUSPENDED`**: Temporarily halted due to compliance / regulatory audit. All operational and clinical writes are blocked.
- **`ARCHIVED`**: Permanently closed institution (read-only historical audit).

---

## 3. Authorization Decision Flow

Every request to a protected resource is evaluated through the unified Policy Decision Point (PDP):

```text
User 
  ├── Active / Suspended Check
  └── Role Mapping
        ↓
Organization
  ├── Active / Suspended Check
  └── Tenant Match Check
        ↓
Action & Permission
  └── Action Namespace Evaluation (e.g. prescription.sign)
        ↓
Resource & Relationship
  ├── Ownership Check
  ├── Care Team Assignment Check
  └── Caregiver Delegation Check
        ↓
Purpose & Consent
  ├── Declared Purpose (e.g., DIRECT_TREATMENT)
  ├── Active Patient Consent Check
  └── Allowed Scope Check (DEMOGRAPHICS vs FULL_CLINICAL)
        ↓
Emergency Override (Break-Glass)
  └── Active Break-Glass Session Check
        ↓
[ALLOW] ───► Dynamic Payload Redaction (Field Sanitization)
   OR
[DENY]  ───► Security-Critical Denial Audit Logging (AuthorizationDenialAudit)
```

---

## 4. Consent Scopes & Purpose Codes

### Consent Scopes (`PatientDataScope`)
- `DEMOGRAPHICS`: Name, Age, Gender, Blood Group, District, Ward.
- `LOCATION_CONTACT`: Phone, Address, Emergency Contact Name & Phone.
- `CLINICAL_VITALS`: Blood Pressure, Pulse, SpO2, Temperature, Blood Sugar, Pain Scale.
- `MEDICAL_HISTORY`: Diagnoses, Medical Conditions, Care Goals, Care Plans.
- `MEDICATION_PLAN`: Prescribed Drugs, Dosages, Schedules, Administration History.
- `FULL_CLINICAL`: Complete unredacted electronic medical record.

### Purpose Codes (`ConsentPurpose`)
- `DIRECT_TREATMENT`: Direct in-person or telemedicine clinical consultation.
- `EMERGENCY_CARE`: Emergency ambulance dispatch and acute resuscitation.
- `HOME_VISIT_CARE`: Palliative nursing care and routine home visit.
- `VOLUNTEER_LOGISTICS`: Transportation, food kit, and welfare delivery.
- `EQUIPMENT_SUPPORT`: Oxygen concentrator, hospital bed, or wheelchair loan & maintenance.
- `RESEARCH_AUDIT`: Anonymized clinical governance and epidemiology reporting.
- `ADMINISTRATIVE_GOVERNANCE`: Institutional compliance, billing, and scheduling.

---

## 5. Structured Prescription Signing Specification

To guarantee legal enforceability and clinical integrity, prescriptions store a structured cryptographic signature envelope:

```json
{
  "prescription_id": 1042,
  "patient_id": 501,
  "doctor_id": 12,
  "signer_medical_reg_no": "KMC-48291-2018",
  "signing_algorithm": "ECDSA-SHA256",
  "signed_payload_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "signature_bytes": "MEUCIQD...",
  "timestamp_token": "RFC3161-TIMESTAMP-TOKEN-...",
  "cds_override_reason": "Patient is tolerant to opioid titration; monitored by home palliative nurse."
}
```

---

## 6. CareTask Engine Specification

A first-class `CareTask` entity drives multi-disciplinary care coordination:

```text
CareTask
├── Patient (FK)
├── Organization (FK)
├── Task Type: [ASSESSMENT | NURSE_VISIT | DOCTOR_REVIEW | MEDICATION_FOLLOWUP | CAREGIVER_CALLBACK | LAB_TEST | EQUIPMENT_DELIVERY | GENERAL]
├── Title & Description
├── Priority: [CRITICAL | HIGH | MEDIUM | LOW]
├── Status: [PENDING | IN_PROGRESS | COMPLETED | ESCALATED | CANCELLED]
├── Due Date (DateTime)
├── Assigned To: User (FK) / Role (UserRole)
├── Created By: User (FK)
├── Escalation Flags & Reason
└── Completion Evidence & Timestamp
```

### Automatic Event Triggers:
1. **Patient Registration** ➔ Generates `ASSESSMENT` task assigned to Care Coordinator / Primary Nurse.
2. **Critical Vitals Recorded (Pain >= 7, SpO2 < 90)** ➔ Generates immediate `DOCTOR_REVIEW` task.
3. **Missed Home Visit** ➔ Generates `CAREGIVER_CALLBACK` task.
4. **New Prescription Signed** ➔ Generates `MEDICATION_FOLLOWUP` task.

---

## 7. Audit & Denial Logging Specification

### Log Streams:
1. **`PatientAuditLog`**: Patient-centric audit trail protected by SHA-256 blockchain-style hash chain (`previous_hash` + `payload` ➔ `integrity_hash`).
2. **`AuthorizationDenialAudit`**: High-risk access denial stream capturing unauthorized cross-tenant attempts, privilege escalations, and illegal clinical mutations.
3. **`BreakGlassEventReview`**: Comprehensive emergency override lifecycle tracking with justification reason, accessed scopes, automatic expiry, and compliance officer review.

---

## 8. Migration & Backward Compatibility Rules

1. **New Fields on User & Organization**: Must be added with safe defaults (`is_suspended=False`, `is_archived=False`, `department=''`, `service_area=''`).
2. **Existing Roles**: Mapped 1-to-1 without data distortion.
3. **New Models (`CareTask`, `Prescription`, `AuthorizationDenialAudit`)**: Linked with cascade or null-safe foreign keys to preserve referential integrity.
4. **API Backward Compatibility**: Existing endpoints continue functioning with enhanced security checks under `AuthorizationService`.
