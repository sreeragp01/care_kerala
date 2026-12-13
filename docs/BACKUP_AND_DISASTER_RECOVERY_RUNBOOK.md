# 🛡️ CareLink Kerala: Backup & Disaster Recovery Runbook

This runbook establishes standard operating procedures for data protection, continuous replication, point-in-time recovery (PITR), and disaster recovery rehearsals for CareLink Kerala.

---

## ⏱️ Target Recovery Metrics

| Objective | Target SLA | Strategy |
| :--- | :--- | :--- |
| **Recovery Point Objective (RPO)** | **< 15 Minutes** | Write-Ahead Logging (WAL) + Continuous PITR Archival |
| **Recovery Time Objective (RTO)** | **< 30 Minutes** | Automated Failover to Standby Multi-AZ Replicas |
| **Audit Log Immutability Retention** | **7 Years** | WORM (Write Once Read Many) Cloud Storage with SHA-256 Chaining |

---

## 📦 1. Backup Topology & Cadence

```
  ┌────────────────────────────────────────────────────────┐
  │         CareLink Supabase PostgreSQL Production        │
  └──────────────────────────┬─────────────────────────────┘
                             │
     ┌───────────────────────┼───────────────────────┐
     ▼                       ▼                       ▼
┌──────────────┐      ┌──────────────┐      ┌────────────────┐
│  Continuous  │      │ Daily Full   │      │ Weekly Cold    │
│  WAL Stream  │      │ Encrypted    │      │ Air-Gapped     │
│  (PITR 30d)  │      │ Logical Dump │      │ Geo-Redundant  │
└──────────────┘      └──────────────┘      └────────────────┘
```

1. **Continuous WAL Archival:** Supabase automated WAL archiving enables rollback to any second within the preceding 30 days.
2. **Daily Logical Snapshots:** Daily JSON/SQL data dumps encrypted with AES-256 (`backend/scripts/backup_supabase_db.py`).
3. **Weekly Cold Storage:** Off-site replication across two geographic regions in India (South India / Mumbai / Hyderabad).

---

## 🔄 2. Restoration & Verification Checklist

1. **Integrity Validation:** Verify SHA-256 checksum manifest matches backup archive before loading.
2. **Schema Migration Check:** Ensure migrations match `django_migrations` table state.
3. **Audit Chain Re-Verification:** Execute `PatientAuditLog.verify_integrity_chain()` to guarantee zero tampered records during restore.
4. **Tenant Isolation Audit:** Confirm RLS policies are active on the restored database.

---

## 🚨 3. Disaster Failover Protocol

In the event of a catastrophic regional datacenter outage:
1. Promote Read-Replica to Primary in secondary cloud region.
2. Update DNS A-records / CDN gateway endpoints to secondary ingress.
3. Notify regional health authority coordinators via Disaster Mode Broadcast.
