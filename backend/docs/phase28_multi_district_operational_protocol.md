# CareLink Kerala — Phase 28: Multi-District Operational Protocol & Statewide Resilience SOP

## 1. Executive Statement & Scope

CareLink Kerala Phase 28 represents the transition from controlled single-district pilot operations to a **governed, resilient, multi-district statewide healthcare operating platform**.

> **Governance Disclaimer**:  
> *CareLink Kerala has completed its internal production validation program and achieved the defined automated validation gates. Controlled production deployment remains subject to independent security assessment, qualified clinical sign-off, real-world field validation, and regulatory/compliance review.*

---

## 2. Statewide Architectural Topology

```text
                                STATE HEALTH MISSION
                               (State Command Center)
                                         │
        ┌────────────────────────────────┼────────────────────────────────┐
        ↓                                ↓                                ↓
  South Zone Hub                  Central Zone Hub                  North Zone Hub
(TVM, KLM, PTA, ALP)            (KTM, IDK, EKM, TSR)            (PKD, MPM, KKD, WYD, KNR, KSD)
        │                                │                                │
 ┌──────┴──────┐                  ┌──────┴──────┐                  ┌──────┴──────┐
 │ District DH │                  │ District DH │                  │ District DH │
 ├─────────────┤                  ├─────────────┤                  ├─────────────┤
 │ Taluk / CHC │                  │ Taluk / CHC │                  │ Taluk / CHC │
 ├─────────────┤                  ├─────────────┤                  ├─────────────┤
 │ Primary PHC │                  │ Primary PHC │                  │ Primary PHC │
 └──────┬──────┘                  └──────┬──────┘                  └──────┬──────┘
        ↓                                ↓                                ↓
Community Field Teams            Community Field Teams            Community Field Teams
```

Every state, zonal, district, and field interaction flows through the universal governance pipeline:
$$\mathbf{Authentication \to Device\ Trust \to Organization \to Actor\ Category \to Role/Principal \to PDP/ABAC \to Purpose \to Consent \to Audit \to Observability}$$

---

## 3. Actor Taxonomy & Authorization Protocol

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        CARELINK ACTOR TAXONOMY                         │
├────────────────────────────────────────────────────────────────────────┤
│ 1. HUMAN ROLES (18 Roles)                                              │
│    • Platform: SUPER_ADMIN, PLATFORM_ADMIN, SECURITY_ADMIN,            │
│                INTEGRATION_ADMIN                                       │
│    • Tenant/Org: ORG_ADMIN, COMPLIANCE_OFFICER, CARE_COORDINATOR,       │
│                  MODERATOR, RECEPTION, ACCOUNTANT                      │
│    • Clinical: DOCTOR, NURSE, PHARMACIST, AMBULANCE_DRIVER, VOLUNTEER   │
│    • Community: PATIENT, FAMILY_MEMBER, BLOOD_DONOR                    │
├────────────────────────────────────────────────────────────────────────┤
│ 2. SERVICE PRINCIPALS (Machine Operational Identities)                 │
│    • SERVICE_CDS_ENGINE: Clinical decision support, news2 scoring       │
│    • SERVICE_SYSTEM_INTEROP: FHIR R4 / ABDM transformation             │
│    • SERVICE_SYSTEM_SRE: Health metrics, telemetry, backup monitors    │
│    • SERVICE_EMERGENCY_DISPATCH: Automated dispatch & fleet routing    │
│    • SERVICE_SECURITY_AUDIT: Tamper-evident ledger & WORM checks       │
├────────────────────────────────────────────────────────────────────────┤
│ 3. EXTERNAL GATEWAYS (National & Third-Party Integration)              │
│    • ABDM_GATEWAY: National Health Authority Ayushman Bharat Interop   │
│    • FHIR_CONSUMER: External hospital EMR systems                       │
│    • NOTIFICATION_GATEWAY: Push notification and SMS providers          │
│    • GEOCODING_SERVICE: Spatial telemetry and reverse geocoding        │
└────────────────────────────────────────────────────────────────────────┘
```

### Invariants:
1. **Service Principals cannot sign prescriptions or record diagnoses**: Hard PDP barrier enforces `AUTH_DENIED_CLINICAL_AUTHORITY`.
2. **SRE Telemetry Services cannot access PHI**: Enforced via `AUTH_DENIED_SRE_PHI_BARRIER`.
3. **Cross-District Isolation**: A clinical practitioner in District A cannot access records in District B unless an active inter-facility `ClinicalReferral` exists or an emergency `is_break_glass=True` audit event is logged.

---

## 4. Tamper-Evident Audit Ledger & WORM Checkpoints

CareLink Kerala implements canonical RFC 8785 JSON serialization and continuous SHA-256 hash chaining.

```text
[Event N-1 Hash] ──┐
                   ▼
  [Event N Canonical Payload] ──> [SHA-256 Digest] ──> [Event N Hash in DB]
                                                             │
                                                             ▼
                                                   [Event N+1 Hash Link]
```

### WORM Checkpointing:
* **Cadence**: Generated every 24 hours at 00:00 IST or upon completion of 10,000 security/clinical events.
* **External Anchor**: Checkpoint state digests are signed and deposited to external WORM / S3 Object-Locked cold storage.
* **Tamper Verification**: Automated daily cron jobs verify complete chain continuity (`AuditLedgerService.verify_ledger_integrity()`).

---

## 5. Automated Circuit Breakers & Rollback Triggers

During multi-district expansion, any of the following triggers trips an immediate **Statewide Rollout Circuit Breaker**:

| Anomaly Indicator | Trip Threshold | Automated System Response | Escalation Level |
| :--- | :--- | :--- | :--- |
| **Cross-Tenant Leakage** | $\ge 1$ unauthorized exposure | Immediate tenant freeze & PDP revocation | **P1 - Critical** |
| **Clinical Decision Anomaly** | Autonomous Rx attempt detected | Immediate API freeze on AI/CDS endpoints | **P1 - Critical** |
| **Sync Mutation Loss** | $> 0.1\%$ dropped mutations | Force devices to queue-only offline mode | **P2 - High** |
| **API Latency Degradation** | $p_{95} > 2000\text{ms}$ sustained 5m | Halt canary traffic expansion to new districts | **P2 - High** |
| **Error Rate Spike** | $> 2.0\%$ HTTP 5xx errors | Auto-rollback canary to previous stable release | **P1 - Critical** |

---

## 6. Multi-District 4-Gate Decision Framework

```text
                                PHASE 28 ROLLOUT
                                       │
         ┌───────────────────┬─────────┴─────────┬───────────────────┐
         ↓                   ↓                   ↓                   ↓
   GATE A: TECH       GATE B: SEC         GATE C: CLIN        GATE D: OPS
   • 0 Drops (5000)   • PDP Isolation     • NEWS2 Accuracy    • 14 Districts
   • p95 < 2000ms     • WORM Checkpoint   • 0% Auto-Rx        • Fleet Active
   • DR Verified      • Zero IDOR         • Justifications    • On-Call Ready
         │                   │                   │                   │
         └───────────────────┼───────────────────┘                   │
                             ↓                                       ↓
                     ALL 4 GATES PASS ───────────────────────────────┘
                             ↓
              STATEWIDE PRODUCTION OPERATIONAL
```

---

## 7. Strict Demarcation: Phase 28 vs Phase 29

```text
┌────────────────────────────────────────────────────────────────────────┐
│ PHASE 28: MULTI-DISTRICT OPERATIONAL RESILIENCE (Patient-Level Core)   │
│ • Deterministic patient encounters, prescriptions, and MAR records     │
│ • Doctor retains mandatory clinical authority with override logging    │
│ • Strict individual DPDP consent and ABAC boundary                     │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 29: POPULATION HEALTH INTELLIGENCE (Macro-Level Governance)      │
│ • Aggregated epidemiological trends across 1,034 Local Panchayats      │
│ • Palliative care deficit mapping and palliative nurse route planning  │
│ • Statewide ambulance fleet predictive positioning                     │
│ • STRICT RULE: ZERO automated diagnostic or prescription power         │
└────────────────────────────────────────────────────────────────────────┘
```
