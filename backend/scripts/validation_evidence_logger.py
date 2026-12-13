"""
CareLink Kerala — Phase 25 Validation Evidence Logger
Standardized structured evidence logging for all adversarial validation tests.
Every test produces an immutable evidence record capturing scenario, actor, payload,
HTTP status, reason code, audit confirmation, data integrity check, and latency.
"""
import os
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional

EVIDENCE_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "validation_evidence")
os.makedirs(EVIDENCE_OUTPUT_DIR, exist_ok=True)

class ValidationEvidenceRecord:
    def __init__(
        self,
        test_id: str,
        category: str,
        scenario: str,
        actor_role: str,
        tenant: str,
        input_payload: Any,
        expected_result: str,
        actual_result: str,
        http_status: Optional[int],
        audit_event_logged: bool,
        data_integrity_verified: bool,
        latency_ms: float,
        evidence_notes: str,
        passed: bool
    ):
        self.test_id = test_id
        self.category = category
        self.scenario = scenario
        self.actor_role = actor_role
        self.tenant = tenant
        self.input_payload = input_payload
        self.expected_result = expected_result
        self.actual_result = actual_result
        self.http_status = http_status
        self.audit_event_logged = audit_event_logged
        self.data_integrity_verified = data_integrity_verified
        self.latency_ms = round(latency_ms, 2)
        self.timestamp = datetime.utcnow().isoformat() + "Z"
        self.environment = "CareLink-Staging-Adversarial-Harness"
        self.evidence_notes = evidence_notes
        self.status = "PASS" if passed else "FAIL"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_id": self.test_id,
            "category": self.category,
            "scenario": self.scenario,
            "actor_role": self.actor_role,
            "tenant": self.tenant,
            "input_payload": self.input_payload,
            "expected_result": self.expected_result,
            "actual_result": self.actual_result,
            "http_status": self.http_status,
            "audit_event_logged": self.audit_event_logged,
            "data_integrity_verified": self.data_integrity_verified,
            "latency_ms": self.latency_ms,
            "timestamp": self.timestamp,
            "environment": self.environment,
            "evidence_notes": self.evidence_notes,
            "status": self.status,
            "passed": (self.status == "PASS")
        }


class EvidenceCollector:
    _records = []

    @classmethod
    def record(cls, record: ValidationEvidenceRecord):
        cls._records.append(record)
        
        # Write to category JSON file
        cat_file = os.path.join(EVIDENCE_OUTPUT_DIR, f"{record.category.lower().replace(' ', '_')}_evidence.jsonl")
        with open(cat_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record.to_dict()) + "\n")

    @classmethod
    def get_all_records(cls):
        return cls._records

    @classmethod
    def generate_summary_report(cls) -> Dict[str, Any]:
        total = len(cls._records)
        passed = sum(1 for r in cls._records if r.status == "PASS")
        failed = total - passed
        return {
            "total_adversarial_tests": total,
            "passed": passed,
            "failed": failed,
            "pass_rate_percentage": round((passed / total * 100), 2) if total > 0 else 0,
            "generated_at": datetime.utcnow().isoformat() + "Z"
        }
