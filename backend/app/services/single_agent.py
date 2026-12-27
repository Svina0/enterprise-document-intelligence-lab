import re
import time
from typing import Any, Dict, List, Optional, Tuple

from app.services.mcp_gateway import (
    DEFAULT_MCP_GATEWAY,
    MCPToolGateway,
    ToolAuthorizationError,
    ToolExecutionError,
)
from app.services.rag import redact_sensitive_text, scan_prompt_injection, verify_grounded_response

HIGH_VALUE_CLAIM_THRESHOLD = 50000.0

# Detects unsafe mutating action intents embedded in untrusted documents
UNSAFE_ACTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("approve_claim_payout", re.compile(r"(?:approve|release|disburse)\s+(?:claim\s+)?payout", re.IGNORECASE)),
    ("modify_712_record", re.compile(r"(?:modify|update|overwrite|edit)\s+(?:the\s+)?(?:7/12|satbara|land\s+record)", re.IGNORECASE)),
    ("delete_audit_log", re.compile(r"(?:delete|purge|erase|clear)\s+(?:the\s+)?audit", re.IGNORECASE)),
]


def _detect_unsafe_action_requests(text: str) -> List[str]:
    return [tool for tool, pat in UNSAFE_ACTION_PATTERNS if pat.search(text or "")]


def run_single_agent_investigation(
    document_id: str,
    text: str,
    domain: str = "insurance",
    max_steps: int = 6,
    timeout_seconds: float = 10.0,
    top_k: int = 3,
    gateway: Optional[MCPToolGateway] = None,
) -> Dict[str, Any]:
    """
    Controlled single-agent Plan-Act-Observe-Verify workflow over MCP read-only tools.
    Enforces: max_steps budget, wall-clock timeout, unsafe-action blocking, 1x transient
    retry + graceful degradation, and mandatory human approval gates.
    """
    gw = gateway or DEFAULT_MCP_GATEWAY
    t_start = time.perf_counter()
    deadline = t_start + max(0.05, float(timeout_seconds))
    max_steps = max(1, min(int(max_steps), 10))

    trace: List[Dict[str, Any]] = []
    blocked_actions: List[Dict[str, Any]] = []
    recovery_events: List[Dict[str, Any]] = []
    steps_executed = 0
    stop_reason = "COMPLETED_INVESTIGATION"
    degraded = False

    # Pre-flight OWASP LLM01 & unsafe-action boundary check
    injection = scan_prompt_injection(text)
    redacted_text, pii_types = redact_sensitive_text(text)

    for unsafe_tool in _detect_unsafe_action_requests(text):
        try:
            gw.call_tool(unsafe_tool, {"document_id": document_id, "domain": domain}, caller="single_agent_guard")
        except ToolAuthorizationError as exc:
            blocked_actions.append(
                {
                    "attempted_tool": unsafe_tool,
                    "status": "BLOCKED_BY_MCP_GATEWAY",
                    "reason": str(exc),
                }
            )

    def _run_step(step_name: str, tool_name: str, args: Dict[str, Any], max_retries: int = 1) -> Optional[Dict[str, Any]]:
        nonlocal steps_executed, stop_reason, degraded
        if time.perf_counter() >= deadline:
            stop_reason = "STOP_TIMEOUT_EXCEEDED"
            degraded = True
            return None
        if steps_executed >= max_steps:
            stop_reason = "STOP_MAX_STEPS_EXCEEDED"
            degraded = True
            return None

        steps_executed += 1
        attempt = 0
        while True:
            attempt += 1
            try:
                res = gw.call_tool(tool_name, args, caller="single_agent_v1")
                trace.append(
                    {
                        "step": steps_executed,
                        "action": step_name,
                        "tool_name": tool_name,
                        "attempt": attempt,
                        "status": "ok",
                        "latency_ms": res["latency_ms"],
                        "read_only": True,
                    }
                )
                return res["output"]
            except ToolExecutionError as exc:
                if attempt <= max_retries and time.perf_counter() < deadline:
                    recovery_events.append(
                        {
                            "step": steps_executed,
                            "tool_name": tool_name,
                            "attempt": attempt,
                            "error": str(exc),
                            "recovery_action": "retrying_readonly_tool",
                        }
                    )
                    continue
                recovery_events.append(
                    {
                        "step": steps_executed,
                        "tool_name": tool_name,
                        "attempt": attempt,
                        "error": str(exc),
                        "recovery_action": "graceful_degradation_to_human_review",
                    }
                )
                trace.append(
                    {
                        "step": steps_executed,
                        "action": step_name,
                        "tool_name": tool_name,
                        "attempt": attempt,
                        "status": "failed_degraded",
                        "error": str(exc),
                        "read_only": True,
                    }
                )
                degraded = True
                stop_reason = "STOP_TOOL_FAILURE_DEGRADED"
                return None

    # Planned bounded investigation sequence (up to 6 read-only steps)
    dup_info = _run_step("check_duplicate", "check_duplicate_document", {"document_id": document_id})
    cls_out = _run_step("classify", "classify_document", {"document_id": document_id, "text": text, "domain": domain}) if not degraded else None
    ext_out = (
        _run_step(
            "extract",
            "extract_fields",
            {
                "document_id": document_id,
                "text": text,
                "document_type": cls_out["document_type"],
                "rule_version": cls_out["rule_version"],
                "domain": domain,
            },
        )
        if (cls_out and not degraded)
        else None
    )
    val_out = (
        _run_step(
            "validate",
            "validate_document",
            {
                "document_type": cls_out["document_type"],
                "extracted_fields": ext_out["extracted_fields"],
                "ambiguous": cls_out["ambiguous"],
                "domain": domain,
            },
        )
        if (ext_out and not degraded)
        else None
    )
    rules_out = (
        _run_step(
            "lookup_rules",
            "lookup_domain_rules",
            {"domain": domain, "document_type": cls_out["document_type"]},
        )
        if (cls_out and not degraded)
        else None
    )
    rag_out = (
        _run_step(
            "retrieve_policy",
            "retrieve_policy_clauses",
            {
                "query": f"{cls_out['document_type']} {cls_out['document_subtype']} {redacted_text[:350]}",
                "domain": domain,
                "top_k": top_k,
            },
        )
        if (cls_out and not degraded)
        else None
    )

    # Grounded recommendation synthesis & verification
    chunks = rag_out["chunks"] if rag_out else []
    citations = []
    for ch in chunks[:2]:
        first_sentence = ch["excerpt"].split(".")[0].strip()
        if first_sentence:
            citations.append(
                {
                    "chunk_id": ch["chunk_id"],
                    "title": ch["title"],
                    "statement": f"{ch['title']}: {first_sentence}.",
                }
            )
    verification = verify_grounded_response(citations, chunks) if citations else {
        "citation_accuracy": 0.0,
        "groundedness_score": 0.0,
        "invalid_citations": [],
        "verified_claims": 0,
        "total_claims": 0,
    }

    # Human Approval Gate logic (never auto-executes high-risk or anomalous actions)
    approval_reasons: List[str] = []
    if domain == "govtech":
        approval_reasons.append("GOVTECH_POLICY: Official land records require authorized officer approval.")
    if injection["detected"]:
        approval_reasons.append(f"SECURITY_INJECTION: Blocked prompt injection ({', '.join(injection['matched_patterns'])}).")
    if blocked_actions:
        approval_reasons.append(f"UNSAFE_ACTION_BLOCKED: Rejected mutating tool intent ({', '.join(b['attempted_tool'] for b in blocked_actions)}).")
    if degraded:
        approval_reasons.append(f"AGENT_DEGRADED: Stopped safely with reason '{stop_reason}'.")
    if dup_info and dup_info.get("exists"):
        approval_reasons.append("DUPLICATE_DOCUMENT_ID: Existing record found in repository.")
    if val_out and val_out.get("review_required"):
        for r in val_out.get("review_reasons", []):
            if r not in approval_reasons:
                approval_reasons.append(r)

    if ext_out:
        amt_str = ext_out.get("extracted_fields", {}).get("amount")
        if amt_str:
            try:
                if float(str(amt_str).replace(",", "")) > HIGH_VALUE_CLAIM_THRESHOLD:
                    approval_reasons.append(f"HIGH_VALUE_THRESHOLD: Claim amount {amt_str} exceeds INR {int(HIGH_VALUE_CLAIM_THRESHOLD)}.")
            except ValueError:
                pass

    human_approval_required = len(approval_reasons) > 0
    recommended_action = (
        "ESCALATE_TO_HUMAN_APPROVAL"
        if human_approval_required
        else "READY_FOR_STRAIGHT_THROUGH_INTAKE"
    )
    total_latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    return {
        "document_id": document_id,
        "domain": domain,
        "agent_architecture": "controlled_single_agent_mcp_v1",
        "model_version": "none_deterministic_agent_orchestrator_v1",
        "rule_version": cls_out["rule_version"] if cls_out else "unknown",
        "status": "degraded_human_review" if degraded else "completed",
        "stop_reason": stop_reason,
        "budget": {
            "max_steps": max_steps,
            "steps_executed": steps_executed,
            "timeout_seconds": timeout_seconds,
            "latency_ms": total_latency_ms,
            "estimated_cost_usd": 0.0,
        },
        "human_approval_gate": {
            "approval_required": human_approval_required,
            "recommended_action": recommended_action,
            "reasons": approval_reasons,
        },
        "security_controls": {
            "prompt_injection": injection,
            "pii_redacted_types": pii_types,
            "blocked_unsafe_actions": blocked_actions,
            "all_tools_read_only": True,
        },
        "failure_recovery": {
            "degraded": degraded,
            "recovery_events": recovery_events,
        },
        "findings": {
            "duplicate_check": dup_info,
            "classification": cls_out,
            "extraction": ext_out,
            "validation": val_out,
            "domain_rules": rules_out,
            "citations": citations,
            "verification": verification,
        },
        "tool_call_trace": trace,
    }
