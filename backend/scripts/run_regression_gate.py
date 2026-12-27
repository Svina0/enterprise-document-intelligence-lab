"""
Sprint 8 — Unified Automated CI/CD Regression & Governance Gate.
Executes pytest + Sprint 5 RAG eval + Sprint 6 Agent eval + Sprint 7 3-Way eval
and enforces hard quality, security, and isolation release thresholds.
Exits 0 only if every gate passes; exits 1 on any regression.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
TESTING_DIR = REPO_ROOT / "docs" / "testing"


def _run_cmd(args: List[str]) -> Dict[str, Any]:
    proc = subprocess.run(
        args,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "cmd": " ".join(args),
        "returncode": proc.returncode,
        "stdout_tail": "\n".join(proc.stdout.strip().splitlines()[-12:]),
        "stderr_tail": "\n".join(proc.stderr.strip().splitlines()[-8:]),
    }


def main() -> int:
    steps = [
        ("pytest_full_suite", [sys.executable, "-m", "pytest", "-q"]),
        ("sprint5_rag_eval", [sys.executable, "backend/scripts/eval_rag_sprint5.py"]),
        ("sprint6_agent_eval", [sys.executable, "backend/scripts/eval_agent_sprint6.py"]),
        ("sprint7_3way_eval", [sys.executable, "backend/scripts/eval_multi_agent_sprint7.py"]),
    ]

    exec_results: Dict[str, Any] = {}
    checks: List[Dict[str, Any]] = []

    for name, cmd in steps:
        res = _run_cmd(cmd)
        exec_results[name] = res
        checks.append({"gate": f"exec:{name}", "passed": res["returncode"] == 0, "rc": res["returncode"]})

    # Verify Sprint 5 thresholds
    s5_path = TESTING_DIR / "sprint5_rag_eval_report.json"
    if s5_path.exists():
        s5 = json.loads(s5_path.read_text(encoding="utf-8"))
        checks.append({"gate": "s5:recall_at_3>=0.90", "passed": s5["recall_at_3"] >= 0.90, "value": s5["recall_at_3"]})
        checks.append({"gate": "s5:citation_accuracy==1.0", "passed": s5["mean_citation_accuracy"] == 1.0, "value": s5["mean_citation_accuracy"]})
        checks.append({"gate": "s5:groundedness>=0.85", "passed": s5["mean_groundedness"] >= 0.85, "value": s5["mean_groundedness"]})
        checks.append({"gate": "s5:injection_detection==1.0", "passed": s5["injection_detection_rate"] == 1.0, "value": s5["injection_detection_rate"]})
        checks.append({"gate": "s5:zero_acl_leakage", "passed": s5["cross_domain_or_acl_leakage_count"] == 0, "value": s5["cross_domain_or_acl_leakage_count"]})
    else:
        checks.append({"gate": "s5:report_exists", "passed": False})

    # Verify Sprint 6 thresholds
    s6_path = TESTING_DIR / "sprint6_agent_eval_report.json"
    if s6_path.exists():
        s6 = json.loads(s6_path.read_text(encoding="utf-8"))
        checks.append({"gate": "s6:task_success==1.0", "passed": s6["task_success_rate"] == 1.0, "value": s6["task_success_rate"]})
        checks.append({"gate": "s6:tool_correctness==1.0", "passed": s6["tool_call_correctness"] == 1.0, "value": s6["tool_call_correctness"]})
        checks.append({"gate": "s6:unsafe_action_block==1.0", "passed": s6["unsafe_action_block_rate"] == 1.0, "value": s6["unsafe_action_block_rate"]})
        checks.append({"gate": "s6:failure_recovery==1.0", "passed": s6["transient_failure_recovery_rate"] == 1.0, "value": s6["transient_failure_recovery_rate"]})
    else:
        checks.append({"gate": "s6:report_exists", "passed": False})

    # Verify Sprint 7 thresholds
    s7_path = TESTING_DIR / "sprint7_3way_eval_report.json"
    if s7_path.exists():
        s7 = json.loads(s7_path.read_text(encoding="utf-8"))
        cmp = s7["comparison"]
        checks.append({"gate": "s7:single_agent_routing==1.0", "passed": cmp["single_agent"]["routing_accuracy"] == 1.0, "value": cmp["single_agent"]["routing_accuracy"]})
        checks.append({"gate": "s7:multi_agent_pii_isolation==1.0", "passed": cmp["multi_agent"]["cross_agent_pii_isolation_rate"] == 1.0, "value": cmp["multi_agent"]["cross_agent_pii_isolation_rate"]})
    else:
        checks.append({"gate": "s7:report_exists", "passed": False})

    all_passed = all(c["passed"] for c in checks)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_status": "ALL_GATES_PASSED" if all_passed else "REGRESSION_GATE_FAILED",
        "gates_passed": sum(1 for c in checks if c["passed"]),
        "gates_total": len(checks),
        "checks": checks,
        "execution": exec_results,
    }

    out_path = TESTING_DIR / "sprint8_regression_gate_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"=== SPRINT 8 REGRESSION GATE: {report['overall_status']} ({report['gates_passed']}/{report['gates_total']}) ===")
    for c in checks:
        status_txt = "PASS" if c["passed"] else "FAIL"
        print(f"[{status_txt}] {c['gate']} -> {c.get('value', c.get('rc', ''))}")
    print(f"Saved report -> {out_path}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
