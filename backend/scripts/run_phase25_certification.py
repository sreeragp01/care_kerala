"""
CareLink Kerala — Master Phase 25 Certification Runner
Orchestrates the entire 10-dimension adversarial validation program:
- 25.1 Security Penetration & OWASP
- 25.2 Clinical Safety Invariants
- 25.3 Backup & PITR Cold Restore
- 25.4 Disaster Recovery & Resilience
- 25.5 High-Concurrency Load Benchmarks
- 25.6 FHIR R4 & ABDM Interoperability
- 25.7 Offline Race & Out-of-Order Delivery
- 25.8 Emergency Burst & Fail-Safe Dispatch
- 25.9 AI / CDS Determinism & Guardrails
- 25.10 Privacy, DPDP Act & Tamper-Evident Hash Chains
Compiles and generates the official Phase 25 Production Certification Report.
"""
import os
import sys
import subprocess
import json
import time

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from scripts.validation_evidence_logger import EvidenceCollector, EVIDENCE_OUTPUT_DIR

def run_master_certification():
    print("======================================================================")
    print("[CERTIFICATION] CARELINK KERALA -- PHASE 25 MASTER PRODUCTION CERTIFICATION")
    print("======================================================================")
    t_start = time.time()

    # Clear previous run logs
    if os.path.exists(EVIDENCE_OUTPUT_DIR):
        for fname in os.listdir(EVIDENCE_OUTPUT_DIR):
            if fname.endswith(".jsonl"):
                try:
                    os.remove(os.path.join(EVIDENCE_OUTPUT_DIR, fname))
                except Exception:
                    pass

    django_suites = [
        ("25.1 Security Penetration", "apps.authentication.phase25_security_pentest"),
        ("25.2 Clinical Safety Invariants", "apps.patients.phase25_clinical_safety_audit"),
        ("25.6 FHIR R4 Interoperability", "apps.patients.phase25_fhir_validation"),
        ("25.7 Offline Race & Conflict", "apps.visits.phase25_offline_race_tests"),
        ("25.8 Emergency Burst & Fail-Safe", "apps.network.phase25_emergency_burst_tests"),
        ("25.9 AI / CDS Determinism", "apps.ai_services.phase25_cds_determinism_tests"),
        ("25.10 Privacy & Audit Tamper", "apps.authentication.phase25_privacy_tamper_tests"),
    ]

    all_suites_passed = True

    # 1. Run Django Unit/Adversarial Suites
    print("\n--- [Section 1/3] Executing Adversarial Test Suites ---")
    for name, suite in django_suites:
        print(f"\n[SUITE] Running: {name} ({suite})...")
        cmd = ["py", "-3", "manage.py", "test", suite]
        ret = subprocess.run(cmd, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if ret.returncode != 0:
            print(f"[FAIL] Suite {name} FAILED!")
            all_suites_passed = False
        else:
            print(f"[PASS] Suite {name} PASSED.")

    # 2. Run DR & PITR Drill
    print("\n--- [Section 2/3] Executing Disaster Recovery & PITR Drill ---")
    from scripts.phase25_dr_pitr_drill import run_dr_pitr_drill
    dr_ok = run_dr_pitr_drill()
    if not dr_ok:
        all_suites_passed = False

    # 3. Run Concurrency & Latency Benchmark
    print("\n--- [Section 3/3] Executing Concurrency & Latency Benchmarks ---")
    from scripts.phase25_load_stress_benchmark import run_load_benchmarks
    load_ok = run_load_benchmarks()
    if not load_ok:
        all_suites_passed = False

    t_duration = time.time() - t_start

    # 4. Compile Certification Report from all JSONL evidence logs
    report_path = os.path.join(EVIDENCE_OUTPUT_DIR, "PHASE25_PRODUCTION_CERTIFICATION_REPORT.md")
    all_jsonl_records = []
    seen_test_ids = set()

    # Read all category jsonl files
    for fname in os.listdir(EVIDENCE_OUTPUT_DIR):
        if fname.endswith(".jsonl"):
            fpath = os.path.join(EVIDENCE_OUTPUT_DIR, fname)
            with open(fpath, "r", encoding="utf-8") as jf:
                for line in jf:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        tid = data.get("test_id")
                        # Keep latest record per test_id
                        if tid not in seen_test_ids:
                            seen_test_ids.add(tid)
                            all_jsonl_records.append(data)
                    except Exception:
                        pass

    total_tests = len(all_jsonl_records)
    passed_tests = sum(1 for r in all_jsonl_records if r.get("passed", False) or r.get("status") == "PASS")
    failed_tests = total_tests - passed_tests
    pass_rate = (passed_tests / total_tests * 100) if total_tests > 0 else 100.0

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# CareLink Kerala -- Phase 25 Master Production Certification Report\n\n")
        f.write(f"**Generated At**: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n\n")
        f.write(f"- **Total Adversarial Evidence Records**: {total_tests}\n")
        f.write(f"- **Passed**: {passed_tests} ({pass_rate:.1f}%)\n")
        f.write(f"- **Failed**: {failed_tests}\n")
        f.write(f"- **Execution Duration**: {t_duration:.2f} seconds\n\n")
        f.write("## Master Validation Evidence Matrix\n\n")
        f.write("| Test ID | Domain / Category | Attack / Scenario | Actor / Role | Expected | Actual Result | Latency | Status |\n")
        f.write("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n")
        for r in all_jsonl_records:
            lat = f"{r.get('latency_ms', 0):.2f}ms" if isinstance(r.get('latency_ms'), (int, float)) else str(r.get('latency_ms'))
            is_pass = r.get("passed", False) or r.get("status") == "PASS"
            stat = "**PASS**" if is_pass else "**FAIL**"
            f.write(f"| `{r.get('test_id')}` | {r.get('category')} | {r.get('scenario')} | {r.get('actor_role')} | {r.get('expected_result')} | {r.get('actual_result')} | {lat} | {stat} |\n")

    print("\n======================================================================")
    print(f"[REPORT] Master Certification Report generated at: {report_path}")
    print(f"[STATUS] Final Certification Status: {'PASSED (Certified for Phase 26 Operations)' if all_suites_passed and failed_tests == 0 else 'FAILED'}")
    print("======================================================================\n")
    return all_suites_passed

if __name__ == '__main__':
    success = run_master_certification()
    sys.exit(0 if success else 1)
