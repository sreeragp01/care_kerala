# 📄 CareLink Kerala — Comprehensive Project Overview & Capability Report
**Universal Palliative & Community Healthcare Operations Platform**

---

## 📌 1. Executive Summary

**CareLink Kerala** is an enterprise-grade, multi-tenant digital healthcare and palliative care platform engineered to streamline and elevate community-based healthcare delivery across Kerala. 

The platform bridges the gap between **patients, caregivers, palliative nurses, specialized doctors, volunteers, ambulances, blood donors, and healthcare organizations**. By integrating field operations, clinical vitals tracking, route optimization for home visits, inventory management, emergency SOS dispatch, and verified medical fundraising, CareLink Kerala empowers healthcare providers to deliver compassionate, efficient, and audited care directly to patients' doorsteps.

---

## 🛠️ 2. Technology Stack Architecture

The system is built on a modern, decoupled, scalable, and secure architecture designed to support high-reliability operations and low-bandwidth rural connectivity.

```
┌────────────────────────────────────────────────────────────────────────┐
│                   Cross-Platform Client (Flutter)                      │
│      Android  •  iOS  •  Web  •  Offline-First SQLite Cache            │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ HTTPS / REST API / JWT
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│               Backend & Application Tier (Django REST Framework)       │
│   • Multi-Tenant Isolation Middleware   • RBAC Security Engine         │
│   • Clinical Triage & AI Services       • Asynchronous Task Workers    │
└───────────────────┬─────────────────────────────────┬──────────────────┘
                    │                                 │
                    ▼                                 ▼
┌──────────────────────────────────────┐  ┌──────────────────────────────┐
│ Database Tier (Supabase PostgreSQL)  │  │ Message Broker & Cache       │
│ • Row Level Security (RLS) Enabled   │  │ • Redis / Celery             │
│ • Point-in-Time Recovery (WAL)       │  │ • Firebase Cloud Messaging   │
│ • Encrypted Storage & Audit Logs     │  │   (Realtime Push Alerts)     │
└──────────────────────────────────────┘  └──────────────────────────────┘
```

| Layer | Technologies Used | Key Purpose |
| :--- | :--- | :--- |
| **Mobile & Frontend** | **Flutter (Dart 3)**, Google Fonts, FL Charts, QR Flutter, SQLite | High-performance, cross-platform mobile app (Android/iOS/Web) with offline data sync for rural field workers. |
| **Backend & APIs** | **Python 3.11+, Django 5, Django REST Framework (DRF)** | Enterprise REST API backend, multi-tenant architecture, automated JWT authentication, and clinical business logic. |
| **Database & Cloud** | **Supabase Managed PostgreSQL** | Relational data persistence with strict Row Level Security (RLS), ACID compliance, and automated WAL backups. |
| **Async & Notifications** | **Redis, Celery, Firebase Cloud Messaging (FCM)** | Asynchronous background processing for critical alerts, scheduled home visits, and instant push notifications. |
| **DevOps & Deployment**| **Docker, Docker Compose, Gunicorn, NGINX, GitHub Actions** | Containerized micro-deployments, automated CI/CD pipelines, and zero-downtime rollouts. |

---

## 🌟 3. Core Functions & Features Provided

CareLink Kerala delivers **12 modular functional subsystems**:

### 1. 🩺 Patient & Palliative Care Management (EMR)
* **Comprehensive Patient Profiles:** Full demographic records, palliative disease categorization (oncology, geriatric, chronic kidney disease, etc.), mobility status, and emergency contacts.
* **Clinical Vitals & Trend Tracking:** Real-time logging of SpO₂, Blood Pressure, Blood Glucose, Pulse, Temperature, and Pain Scale ratings with dynamic trend graphs (`fl_chart`).
* **Individualized Care Plans & Care Goals:** Multi-disciplinary care goal setting and customized palliative treatment protocols.
* **Medication Administration Records (MAR):** Daily dosage tracking, schedules, and caregiver medication verification.
* **Medical Equipment Loaning:** Tracking of issued high-value palliative equipment (oxygen concentrators, suction machines, hospital beds, wheelchairs) with return dates and maintenance tracking.
* **Caregiver Delegation:** Secure read/write access delegation for primary family caregivers.

### 2. 🚐 Palliative Home Visit & Field Operations
* **Home Visit Scheduling:** Direct scheduling and priority dispatch for nurses and community palliative teams.
* **Route & Multi-Stop Optimization:** Geolocation-assisted route planning to minimize travel time between patient homes in rural wards.
* **Field Check-In / Check-Out:** Time-stamped visit confirmation, geo-tagged clinical observations, and follow-up reminders.

### 3. 🏥 Doctor Network & OPD Queue Management
* **Doctor & Specialist Registry:** Directory of general physicians, oncologists, pain management specialists, and palliative consultants.
* **Digital OPD Queue & Token System:** Live token generation, wait-time estimation, patient check-in workflows, and queue pause/resume controls.
* **Tele-Consultation & Appointment Requests:** Patient booking workflows with confirmation, rescheduling, and doctor availability calendars.

### 4. 🚨 Emergency SOS & Ambulance Fleet Dispatch
* **1-Tap Distress Button:** Instant emergency broadcasting sending patient medical background and live GPS coordinates.
* **Ambulance Fleet Management:** Real-time driver dispatching, status tracking (Available, En Route, On-Scene, Hospital Inbound), and hospital hand-off protocols.

### 5. 🩸 Emergency Blood Donor Directory
* **Geo-Localized Donor Directory:** Filter donors instantly by Blood Group (`A+`, `B+`, `O+`, `AB+`, `O-`, Bombay blood group, etc.) and Panchayat/District.
* **Urgent Blood Broadcasts:** Automated broadcast alerts for emergency hospital transfusions and surgical needs.
* **Donation History & Eligibility Checker:** Tracking last donation dates to ensure donor safety (90-day intervals).

### 6. 💊 Pharmacy & Medical Inventory Control
* **Palliative Drug & Consumables Tracking:** Real-time inventory of analgesics, morphine/palliative drugs, dressings, catheter sets, and nutritional feeds.
* **Batch & Expiry Management:** Automated alerts for approaching expiry dates and critical low-stock thresholds.
* **Transparent Dispensing Audit:** Log of every medicine transaction linked to specific patient prescriptions.

### 7. 🤝 Volunteer Coordination & Community Network
* **Volunteer Onboarding & Skill Mapping:** Tagging volunteers by availability and skills (transport assistance, elderly companionship, nursing aid, event support).
* **Community Task Allocation:** Assigning volunteers to support patient families with errands, grocery deliveries, or respite care.

### 8. 💝 Medical Crowdfunding & Transparent Donations
* **Verified Patient Fundraisers:** Need-based medical fundraising for treatments, procedures, and daily palliative supplies.
* **Transparent Donation Ledger:** Direct donation tracking, public campaign progress bars, and financial transparency receipts.

### 9. 🤖 Clinical Decision Support (CDS) & Protocol Governance
* **Deterministic Clinical Risk Classification:** Clinical decision support engine implementing validated protocols (**NEWS2 v2.1**, **WHO 3-Step Analgesic Ladder**, **IAPC Guidelines**). Provides **High-risk CDS classification** based on acute physiological triggers (e.g., severe hypoxia, hypertensive crisis, extreme pain).
* **Data Incompleteness & Uncertainty Quantification:** Explicit uncertainty scoring (e.g., `0.05` high confidence with full vitals vs `0.35` elevated uncertainty when key vital signs are omitted).
* **Physician Override Governance:** Permanent audit logging of all clinician overrides of AI/protocol recommendations with clinical rationale.

### 10. 🔒 Defense-in-Depth Security & Consent Governance
* **Multi-Tenant Architecture:** Strict cryptographic and object-level data isolation (BOLA/IDOR defense) between independent palliative organizations.
* **Purpose-Aware Consent Engine (ABAC):** Granular authorization combining **Role + Patient Consent + Purpose of Use** (e.g., logistics vs emergency care).
* **Break-Glass Emergency Protocol:** Time-bounded, audited emergency elevation requiring mandatory clinical justification and post-event administrative audit sign-off.
* **Tamper-Evident Cryptographic Audit Logging:** SHA-256 hash-chained immutable audit trail (`PatientAuditLog.verify_integrity_chain`) ensuring legal and clinical compliance.
* **Offline Replay & Clock-Skew Protection:** Freshness window validation rejecting stale (>30 days) or future-skewed mutations.

### 11. 🌐 Interoperability Foundation & Subsystem Observability
* **HL7 FHIR R4 Foundation:** Native schema adapters for `Patient`, `Observation` (standard LOINC codes `2708-6`, `8867-4`, `85354-9`, `72514-3`), `MedicationStatement`, and `Bundle` collection export.
* **ABDM Data Model Readiness:** Architecture designed for seamless future binding to Ayushman Bharat Digital Mission (ABDM) milestones.
* **Real-Time Observability & Telemetry API (`/api/health/observability/`):** Real-time monitoring of sync throughput, idempotency duplicates, notification fallbacks, and clinician override rates.

---

## 🚦 4. Formal CareLink Production Release Gate Matrix

| Verification Pillar | Scope & Standard | Status |
| :--- | :--- | :---: |
| **Unit & Subsystem Tests** | 54 Comprehensive Automated Tests across all modules | ✅ PASSED (100%) |
| **Multi-Tenant IDOR/BOLA Defense** | Cross-Organization Boundary & Object-Level Authorization | ✅ PASSED |
| **RBAC / ABAC Consent Engine** | Purpose-based data sanitization & role boundaries | ✅ PASSED |
| **Cryptographic Audit Chain** | SHA-256 Tamper Detection & Integrity Verification | ✅ PASSED |
| **Offline Sync 2.0 & Replay Defense** | Idempotency, Timestamp Freshness Window & Clinical Merging | ✅ PASSED |
| **Clinical Decision Governance** | NEWS2 v2.1 Protocol Registry & Clinician Override Auditing | ✅ PASSED |
| **HL7 FHIR R4 Schema Validation** | LOINC / UCUM standardized health resource exports | ✅ PASSED |
| **Multi-Channel Notification Fallback** | In-App, FCM Push, SMS Gateway, and WhatsApp Routing | ✅ PASSED |
| **Disaster Mode Triage** | Bedridden Category A zone prioritization & evacuation lists | ✅ PASSED |
| **Flutter Mobile Client Analysis** | Zero fatal errors across all Dart screens and widgets | ✅ PASSED (0 Errors) |
| **High-Volume Load Testing** | Staging load simulation (>1,000 req/sec) | ⏳ PENDING (Phase 16) |
| **Backup & PITR Live Rehearsal** | Point-in-time recovery failover test | ⏳ PENDING (Phase 16) |
| **Disaster Recovery Multi-AZ Failover**| Cross-region failover drill | ⏳ PENDING (Phase 16) |
| **External Clinical & Security Audit** | Independent review & penetration audit | ⏳ PENDING (Phase 16) |
| **Real-World Palliative Field Pilot** | Supervised field trial with active clinical units | ⏳ PENDING (Phase 16) |

---

## 🎯 5. Value Proposition for Supporters & Stakeholders

| Stakeholder | Key Benefits Delivered |
| :--- | :--- |
| **Patients & Families** | Immediate access to home palliative visits, free equipment loans, emergency SOS, and dignified home care. |
| **Palliative Nurses & Doctors** | Drastically reduced paperwork, digital vitals charting, smart route planning, and real-time alerts for critical patient degradation. |
| **NGOs & Clinics** | Full operational visibility, automated donor & inventory tracking, verified compliance reports, and multi-tenant scalability. |
| **Government & Health Depts.** | Unified health data telemetry, regional palliative coverage insights, and disaster response readiness. |
| **Donors & Philanthropists** | 100% transparency on donation utilization, verified patient campaigns, and direct impact tracking. |

---

## 🚀 6. Phase 16: Production Infrastructure & Real Integration Roadmap

```
CARELINK PRODUCTION INFRASTRUCTURE (PHASE 16)
       │
       ├── Supabase PostgreSQL (Managed Replication + Automated WAL)
       ├── Firebase Cloud Messaging (Live Push Notification Dispatch)
       ├── Redis 7 + Celery Distributed Task Workers
       ├── Docker & NGINX Reverse Proxy with Automated TLS / SSL
       ├── Secrets Management (Environment-Encrypted Key Vault)
       ├── Automated Backup & Disaster Recovery Pipelines
       └── Real-World Palliative Clinical Pilot Deployment
```

