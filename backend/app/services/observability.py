from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Dict, List

from app.database import get_connection, init_db
from app.services.classification import load_taxonomy

PROMPT_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "config" / "prompt_registry_v1.json"

# Reference baseline metrics from Sprints 4-7 synthetic datasets for drift checks
REFERENCE_BASELINE = {
    "expected_unclassified_rate": 0.15,
    "expected_review_rate": 0.65,
    "max_unclassified_delta_warning": 0.15,
    "max_unclassified_delta_alert": 0.30,
    "max_review_rate_delta_warning": 0.25,
}


def get_daily_cost_cap_usd() -> float:
    raw = os.getenv("DAILY_COST_CAP_USD", "5.00")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 5.0


def load_prompt_registry() -> Dict[str, Any]:
    if not PROMPT_REGISTRY_PATH.exists():
        raise FileNotFoundError(f"Prompt registry not found at {PROMPT_REGISTRY_PATH}")
    return json.loads(PROMPT_REGISTRY_PATH.read_text(encoding="utf-8"))


def record_telemetry_event(
    trace_id: str,
    endpoint: str,
    method: str,
    status_code: int,
    latency_ms: float,
    estimated_cost_usd: float = 0.0,
) -> None:
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO telemetry_events
            (trace_id, endpoint, method, status_code, latency_ms, estimated_cost_usd, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (trace_id, endpoint, method, int(status_code), float(latency_ms), float(estimated_cost_usd), now),
        )
        conn.commit()
    finally:
        conn.close()


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    idx = max(0, min(idx, len(sorted_vals) - 1))
    return round(sorted_vals[idx], 2)


def get_version_manifest(api_version: str) -> Dict[str, Any]:
    ins_tax = load_taxonomy("insurance")
    gov_tax = load_taxonomy("govtech")
    prompts = load_prompt_registry()
    return {
        "api_version": api_version,
        "taxonomies": {
            "insurance": ins_tax["rule_version"],
            "govtech": gov_tax["rule_version"],
        },
        "prompt_registry_version": prompts["registry_version"],
        "prompts": {
            k: {
                "prompt_version": v["prompt_version"],
                "default_model": v["default_model"],
                "guardrails": v["guardrails"],
            }
            for k, v in prompts["prompts"].items()
        },
        "live_llm_configured": bool(os.getenv("GEMINI_API_KEY")),
        "active_llm_model": os.getenv("GEMINI_MODEL", "none_deterministic_fallback")
        if os.getenv("GEMINI_API_KEY")
        else "none_deterministic_fallback",
    }


def get_operational_metrics() -> Dict[str, Any]:
    init_db()
    conn = get_connection()
    try:
        t_rows = conn.execute(
            "SELECT endpoint, status_code, latency_ms, estimated_cost_usd FROM telemetry_events"
        ).fetchall()
        doc_count = conn.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]
        rev_count = conn.execute("SELECT COUNT(*) AS c FROM reviews").fetchone()["c"]
        pending_rev = conn.execute(
            "SELECT COUNT(*) AS c FROM reviews WHERE status = 'Pending Review'"
        ).fetchone()["c"]
        audit_rows = conn.execute(
            "SELECT event_type, payload_json FROM audit_events"
        ).fetchall()
    finally:
        conn.close()

    total_reqs = len(t_rows)
    errors = sum(1 for r in t_rows if int(r["status_code"]) >= 400)
    latencies = sorted(float(r["latency_ms"]) for r in t_rows)
    total_cost = round(sum(float(r["estimated_cost_usd"]) for r in t_rows), 6)
    cost_cap = get_daily_cost_cap_usd()

    injection_alerts = 0
    unsafe_blocks = 0
    for ar in audit_rows:
        try:
            payload = json.loads(ar["payload_json"])
        except Exception:
            continue
        if payload.get("prompt_injection_detected"):
            injection_alerts += 1
        blocked = payload.get("blocked_unsafe_actions")
        if isinstance(blocked, list) and blocked:
            unsafe_blocks += len(blocked)

    return {
        "requests_total": total_reqs,
        "error_responses_4xx_5xx": errors,
        "error_rate": round(errors / total_reqs, 4) if total_reqs else 0.0,
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "documents_processed": doc_count,
        "reviews_created": rev_count,
        "reviews_pending": pending_rev,
        "human_review_rate": round(rev_count / doc_count, 4) if doc_count else 0.0,
        "security_telemetry": {
            "prompt_injection_alerts": injection_alerts,
            "unsafe_tool_blocks": unsafe_blocks,
        },
        "cost_governance": {
            "estimated_cost_usd": total_cost,
            "daily_cost_cap_usd": cost_cap,
            "cap_utilization_pct": round((total_cost / cost_cap) * 100.0, 2) if cost_cap > 0 else 0.0,
            "budget_status": "EXCEEDED" if (cost_cap > 0 and total_cost > cost_cap) else "WITHIN_BUDGET",
        },
    }


def evaluate_operational_drift(min_samples: int = 3) -> Dict[str, Any]:
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT document_type, extracted_json, validation_json FROM documents"
        ).fetchall()
    finally:
        conn.close()

    n = len(rows)
    if n < min_samples:
        return {
            "status": "INSUFFICIENT_DATA",
            "samples_observed": n,
            "min_samples_required": min_samples,
            "signals": [],
        }

    unclassified = sum(1 for r in rows if r["document_type"] == "Other / Unclassified")
    review_req = 0
    zero_field_docs = 0
    for r in rows:
        try:
            v = json.loads(r["validation_json"])
            if v.get("review_required"):
                review_req += 1
        except Exception:
            pass
        try:
            ext = json.loads(r["extracted_json"])
            if not ext:
                zero_field_docs += 1
        except Exception:
            pass

    unclassified_rate = round(unclassified / n, 4)
    review_rate = round(review_req / n, 4)
    empty_extraction_rate = round(zero_field_docs / n, 4)

    uncls_delta = round(unclassified_rate - REFERENCE_BASELINE["expected_unclassified_rate"], 4)
    rev_delta = round(abs(review_rate - REFERENCE_BASELINE["expected_review_rate"]), 4)

    signals: List[str] = []
    status = "OK"
    if uncls_delta >= REFERENCE_BASELINE["max_unclassified_delta_alert"] or empty_extraction_rate >= 0.50:
        status = "DRIFT_ALERT"
        signals.append(
            f"Unclassified rate ({unclassified_rate:.2f}) or empty extraction rate ({empty_extraction_rate:.2f}) exceeds alert threshold."
        )
    elif uncls_delta >= REFERENCE_BASELINE["max_unclassified_delta_warning"] or rev_delta >= REFERENCE_BASELINE["max_review_rate_delta_warning"]:
        status = "WARNING"
        signals.append(
            f"Distribution shift detected: unclassified_delta={uncls_delta:+.2f}, review_rate_delta={rev_delta:.2f}."
        )

    return {
        "status": status,
        "samples_observed": n,
        "observed_metrics": {
            "unclassified_rate": unclassified_rate,
            "review_rate": review_rate,
            "empty_extraction_rate": empty_extraction_rate,
        },
        "reference_baseline": REFERENCE_BASELINE,
        "signals": signals,
    }


def get_pilot_readiness_status() -> Dict[str, Any]:
    """
    Honest, evidence-based readiness status. Explicitly distinguishes
    verified synthetic-lab capabilities from required production controls.
    """
    return {
        "deployment_classification": "LOCAL_SYNTHETIC_PILOT_PROTOTYPE",
        "production_ready": False,
        "verified_lab_controls": [
            "SEC-UPL-01/02/03: 10 MB chunked upload cap, magic-byte allowlist, 20 MP pixel guard, 15s OCR timeout",
            "SEC-OCR-01: Fail-closed Marathi/English Tesseract language-pack check + domain-aware PSM",
            "SEC-RAG-01/02/03/04: Domain/ACL retrieval isolation, OWASP LLM01 scanner, PII redaction, citation verifier",
            "SEC-MCP-01 & SEC-AGT-01/02/03: Read-only MCP tool gateway (403 on write), step/timeout caps, retry & degradation",
            "SEC-MA-01/02/03: Cross-agent PII-stripped handoff envelopes, max_handoffs cap, specialist failure containment",
            "OPS-01/02/03: X-Trace-Id correlation, versioned prompt/rule manifest, telemetry/cost-cap monitoring, drift detection, CI regression gate",
        ],
        "blocking_gaps_before_production": [
            "AUTH-01: Enterprise OIDC/OAuth2 authentication and RBAC (reviewer_id is currently self-asserted)",
            "NET-01: TLS termination, reverse proxy rate limiting, and WAF protection",
            "DATA-01: Managed PostgreSQL/AlloyDB with encryption at rest, backup/PITR, and WORM/hash-chained audit ledger",
            "SEC-AV-01: Antivirus / Content Disarm & Reconstruction (CDR) scanning for untrusted external uploads",
            "PRIV-01: Formal DPDP Act / sector DPIA legal review and retention/deletion automation before processing real citizen/customer PII",
        ],
    }
