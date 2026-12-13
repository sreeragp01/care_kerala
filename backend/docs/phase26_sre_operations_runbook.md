# CareLink Kerala — Phase 26 Master Operations & SRE Governance Runbook

## Overview
Phase 26 establishes the permanent operating framework for CareLink Kerala in production. It defines standard operating procedures across Site Reliability Engineering (SRE), Security Operations (SecOps), Clinical Governance, AI Model Monitoring, Disaster Continuity, and Release Engineering.

---

## 26A — SRE Operations & System Health

### 1. Availability SLA & Objectives
* **Service Level Target**: 99.95% availability for direct clinical and emergency endpoints.
* **Latency SLOs**:
  * $p_{50} \le 50\text{ ms}$
  * $p_{95} \le 200\text{ ms}$
  * $p_{99} \le 500\text{ ms}$

### 2. Monitoring & Health Endpoints
| Endpoint | Check Type | Target Response | Action on Failure |
| :--- | :--- | :--- | :--- |
| `/health/live/` | Liveness | `{"status": "ALIVE"}` | Container restart by orchestrator |
| `/health/ready/` | Readiness | `{"status": "READY"}` | Pull pod from NGINX upstream load balancer |
| `/api/health/metrics/` | Prometheus Telemetry | Prometheus Metrics | Trigger P1 Alert if error rate $> 1\%$ for 2 mins |
| `/api/platform/command-center/` | Operational Pulse | JSON Aggregation | Verify multi-district feeds |

### 3. Incident Management & Severity Levels
* **Severity 1 (P1) — Emergency Outage**: SOS ingestion down, database unresponsive, or clinical writes blocked. Response SLA: $< 15\text{ minutes}$.
* **Severity 2 (P2) — Degraded Feature**: Celery background queue backed up, non-critical AI latency elevated. Response SLA: $< 1\text{ hour}$.
* **Severity 3 (P3) — Minor Operational Bug**: Non-clinical reporting discrepancy. Response SLA: $< 24\text{ hours}$.

---

## 26B — Security Operations (SecOps) & Continuous Monitoring

### 1. Perimeter & Identity Defenses
* **Device Registry Invalidation**: Hardware device revocation immediately terminates all active JWT sessions linked to the device ID.
* **Brute Force Protection**: 5 failed login attempts within 5 minutes triggers a 15-minute temporary IP lock and logs `SecurityEventType.SUSPICIOUS_LOGIN_ATTEMPT`.
* **Tamper-Evident Audit Ingestion**: Audit logs are hashed via SHA-256 upon creation. Automated daily cron scans verify integrity hash matching across all rows.

### 2. Dependency & Vulnerability Scanning
* Automated SBOM generation using `scripts/sbom_dependency_scan.py` in the CI/CD pipeline.
* Zero critical or high CVE vulnerabilities allowed in release containers.

---

## 26C — Clinical Governance & Quality Assurance

### 1. Clinical Invariant Reviews (Quarterly)
* Clinical Director reviews all high-risk CDS alert overrides.
* Audit trail sampling of prescription cryptographic signatures.
* Review of inter-district clinical referral turnaround times.

### 2. Adverse Event Reporting
* Automatic logging of any unexpected medication reaction in `MedicationAdministrationRecord`.
* Instant escalation notification to organization Chief Medical Officer for severe reactions.

---

## 26D — AI & Clinical Decision Support Governance

### 1. Model & Ruleset Registry
* CDS rulesets versioned as immutable definitions (e.g. `WHO_PALLIATIVE_2019_V3.2`).
* Zero model changes permitted in production without clinical board sign-off.

### 2. Safety Invariants
* **Strict Human-in-the-Loop**: AI/CDS output is categorized strictly as guidance. Autonomous prescription, diagnosis, or care plan modification is hard-blocked at the database architecture level.
* **Mandatory Justification**: Any physician override of a HIGH or CRITICAL alert requires documented clinical rationale.

---

## 26E — Disaster Recovery & Continuity

### 1. Backup Schedule & RPO/RTO
* **Continuous Archiving**: PostgreSQL WAL archiving with 1-minute delta sync.
* **Snapshot Backups**: Automated full daily cold snapshots at 02:00 IST via `scripts/db_backup_pitr.py`.
* **Target RPO**: $\le 60\text{ seconds}$.
* **Target RTO**: $\le 5\text{ minutes}$.

### 2. Recovery Drill Frequency
* Monthly automated PITR cold-restore verification drill.

---

## 26F — Release Engineering & Deployment Pipeline

```text
Feature Branch
      ↓
Pull Request & Static Analysis
      ↓
CI Pipeline (Automated Multi-Suite Tests + SBOM Scan)
      ↓
Staging Deployment & Adversarial Validation (Phase 25)
      ↓
Clinical Director & Security Officer Sign-Off
      ↓
Canary Release (10% Traffic in District Hospital Pilot)
      ↓
Full 14-District Production Deployment
      ↓
Continuous Health Telemetry & SRE Monitoring
```

### Rollback Strategy
* Database migration rollback verified via `scripts/migration_rollback.py`.
* Container rollback to previous immutable image tag executable in $< 30\text{ seconds}$.
