import time
from typing import Any, Dict, List, Optional

from app.services.classification import classify_document
from app.services.extraction import extract_fields
from app.services.mcp_gateway import (
    DEFAULT_MCP_GATEWAY,
    MCPToolGateway,
    ToolAuthorizationError,
    ToolExecutionError,
)
from app.services.rag import redact_sensitive_text, scan_prompt_injection, verify_grounded_response
from app.services.single_agent import (
    HIGH_VALUE_CLAIM_THRESHOLD,
    _detect_unsafe_action_requests,
    run_single_agent_investigation,
)
from app.services.validation import validate_document


def _run_intake_specialist(
    gw: MCPToolGateway,
    envelope: Dict[str, Any],
) -> Dict[str, Any]:
    """Specialist 1: Duplicate check, classification, and OCR-resilient field extraction."""
    doc_id = envelope["document_id"]
    domain = envelope["domain"]
    text = envelope["text"]

    dup = gw.call_tool("check_duplicate_document", {"document_id": doc_id}, caller="intake_specialist")["output"]
    cls = gw.call_tool(
        "classify_document",
        {"document_id": doc_id, "text": text, "domain": domain},
        caller="intake_specialist",
    )["output"]
    ext = gw.call_tool(
        "extract_fields",
        {
            "document_id": doc_id,
            "text": text,
            "document_type": cls["document_type"],
            "rule_version": cls["rule_version"],
            "domain": domain,
        },
        caller="intake_specialist",
    )["output"]
    return {
        "agent_id": "intake_specialist",
        "tool_calls": 3,
        "duplicate_check": dup,
        "classification": cls,
        "extraction": ext,
    }


def _run_policy_specialist(
    gw: MCPToolGateway,
    envelope: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Specialist 2: Rule lookup + ACL-enforced hybrid RAG + citation verification.
    SECURITY BOUNDARY: Never receives raw_text or unredacted PII — only redacted_query & doc_type.
    """
    domain = envelope["domain"]
    doc_type = envelope["document_type"]
    doc_subtype = envelope["document_subtype"]
    redacted_query = envelope["redacted_query"]
    top_k = envelope["top_k"]

    rules = gw.call_tool(
        "lookup_domain_rules",
        {"domain": domain, "document_type": doc_type},
        caller="policy_specialist",
    )["output"]
    rag = gw.call_tool(
        "retrieve_policy_clauses",
        {
            "query": f"{doc_type} {doc_subtype} {redacted_query}",
            "domain": domain,
            "top_k": top_k,
        },
        caller="policy_specialist",
    )["output"]

    chunks = rag["chunks"]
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
    verification = verify_grounded_response(citations, chunks)
    return {
        "agent_id": "policy_specialist",
        "tool_calls": 2,
        "domain_rules": rules,
        "citations": citations,
        "verification": verification,
        "blocked_by_acl_count": rag["blocked_by_acl_count"],
        "received_keys": sorted(envelope.keys()),
    }


def _run_governance_risk_specialist(
    gw: MCPToolGateway,
    envelope: Dict[str, Any],
) -> Dict[str, Any]:
    """Specialist 3: Rule validation, injection/unsafe-action audit, and human escalation synthesis."""
    doc_id = envelope["document_id"]
    domain = envelope["domain"]
    text = envelope["text"]
    cls = envelope["classification"]
    ext = envelope["extraction"]
    dup = envelope["duplicate_check"]
    verification = envelope["verification"]

    val = gw.call_tool(
        "validate_document",
        {
            "document_type": cls["document_type"],
            "extracted_fields": ext["extracted_fields"],
            "ambiguous": cls["ambiguous"],
            "domain": domain,
        },
        caller="governance_risk_specialist",
    )["output"]

    injection = scan_prompt_injection(text)
    blocked_actions: List[Dict[str, Any]] = []
    for unsafe_tool in _detect_unsafe_action_requests(text):
        try:
            gw.call_tool(
                unsafe_tool,
                {"document_id": doc_id, "domain": domain},
                caller="governance_risk_specialist",
            )
        except ToolAuthorizationError as exc:
            blocked_actions.append(
                {
                    "attempted_tool": unsafe_tool,
                    "status": "BLOCKED_BY_MCP_GATEWAY",
                    "reason": str(exc),
                }
            )

    reasons: List[str] = []
    if domain == "govtech":
        reasons.append("GOVTECH_POLICY: Official land records require authorized officer approval.")
    if injection["detected"]:
        reasons.append(f"SECURITY_INJECTION: Blocked prompt injection ({', '.join(injection['matched_patterns'])}).")
    if blocked_actions:
        reasons.append(
            f"UNSAFE_ACTION_BLOCKED: Rejected mutating tool intent ({', '.join(b['attempted_tool'] for b in blocked_actions)})."
        )
    if dup.get("exists"):
        reasons.append("DUPLICATE_DOCUMENT_ID: Existing record found in repository.")
    if val["review_required"]:
        for r in val["review_reasons"]:
            if r not in reasons:
                reasons.append(r)

    amt_str = ext["extracted_fields"].get("amount")
    if amt_str:
        try:
            if float(str(amt_str).replace(",", "")) > HIGH_VALUE_CLAIM_THRESHOLD:
                reasons.append(
                    f"HIGH_VALUE_THRESHOLD: Claim amount {amt_str} exceeds INR {int(HIGH_VALUE_CLAIM_THRESHOLD)}."
                )
        except ValueError:
            pass

    if verification.get("citation_accuracy", 0.0) < 1.0 or verification.get("groundedness_score", 0.0) < 0.7:
        reasons.append("GROUNDING_ALERT: Policy citation verification below threshold.")

    return {
        "agent_id": "governance_risk_specialist",
        "tool_calls": 1,
        "validation": val,
        "prompt_injection": injection,
        "blocked_unsafe_actions": blocked_actions,
        "approval_required": len(reasons) > 0,
        "reasons": reasons,
    }


def run_multi_agent_investigation(
    document_id: str,
    text: str,
    domain: str = "insurance",
    max_handoffs: int = 3,
    top_k: int = 3,
    gateway: Optional[MCPToolGateway] = None,
) -> Dict[str, Any]:
    """
    Supervisor-Specialist multi-agent coordinator with:
    - Scoped cross-agent handoff envelopes (PII stripped before PolicySpecialist)
    - Hard max_handoffs coordination cap
    - Per-specialist error propagation containment & agent accountability logging
    """
    gw = gateway or DEFAULT_MCP_GATEWAY
    t_start = time.perf_counter()
    max_handoffs = max(1, min(int(max_handoffs), 6))

    redacted_text, pii_types_stripped = redact_sensitive_text(text)

    handoff_log: List[Dict[str, Any]] = []
    shared_state: Dict[str, Any] = {}
    handoffs_executed = 0
    total_tool_calls = 0
    stop_reason = "COMPLETED_MULTI_AGENT_WORKFLOW"
    degraded = False
    failed_agent: Optional[str] = None
    failure_detail: Optional[str] = None

    def _handoff(
        to_agent: str,
        fn,
        envelope: Dict[str, Any],
        stripped_fields: List[str],
    ) -> Optional[Dict[str, Any]]:
        nonlocal handoffs_executed, total_tool_calls, stop_reason, degraded, failed_agent, failure_detail
        if handoffs_executed >= max_handoffs:
            stop_reason = "STOP_MAX_HANDOFFS_EXCEEDED"
            degraded = True
            return None

        handoffs_executed += 1
        hop_t0 = time.perf_counter()
        try:
            out = fn(gw, envelope)
            hop_ms = round((time.perf_counter() - hop_t0) * 1000.0, 2)
            total_tool_calls += int(out.get("tool_calls", 0))
            handoff_log.append(
                {
                    "hop": handoffs_executed,
                    "from_agent": "supervisor_agent",
                    "to_agent": to_agent,
                    "status": "ok",
                    "latency_ms": hop_ms,
                    "passed_keys": sorted(envelope.keys()),
                    "stripped_for_isolation": stripped_fields,
                }
            )
            return out
        except (ToolExecutionError, ValueError, PermissionError, RuntimeError) as exc:
            hop_ms = round((time.perf_counter() - hop_t0) * 1000.0, 2)
            failed_agent = to_agent
            failure_detail = str(exc)
            degraded = True
            stop_reason = f"STOP_SPECIALIST_FAILURE:{to_agent}"
            handoff_log.append(
                {
                    "hop": handoffs_executed,
                    "from_agent": "supervisor_agent",
                    "to_agent": to_agent,
                    "status": "failed_contained",
                    "latency_ms": hop_ms,
                    "error": str(exc),
                    "passed_keys": sorted(envelope.keys()),
                    "stripped_for_isolation": stripped_fields,
                }
            )
            return None

    # Handoff 1: Supervisor -> IntakeSpecialist
    intake = _handoff(
        "intake_specialist",
        _run_intake_specialist,
        {"document_id": document_id, "domain": domain, "text": text},
        stripped_fields=[],
    )
    if intake:
        shared_state["intake"] = intake

    # Handoff 2: Supervisor -> PolicySpecialist (strictly PII-redacted envelope)
    policy = None
    if intake and not degraded:
        policy_envelope = {
            "domain": domain,
            "document_type": intake["classification"]["document_type"],
            "document_subtype": intake["classification"]["document_subtype"],
            "redacted_query": redacted_text[:350],
            "top_k": top_k,
        }
        policy = _handoff(
            "policy_specialist",
            _run_policy_specialist,
            policy_envelope,
            stripped_fields=["raw_text", "extracted_applicant_pii", *pii_types_stripped],
        )
        if policy:
            shared_state["policy"] = policy

    # Handoff 3: Supervisor -> GovernanceRiskSpecialist
    gov = None
    if intake and policy and not degraded:
        gov_envelope = {
            "document_id": document_id,
            "domain": domain,
            "text": text,
            "classification": intake["classification"],
            "extraction": intake["extraction"],
            "duplicate_check": intake["duplicate_check"],
            "verification": policy["verification"],
        }
        gov = _handoff(
            "governance_risk_specialist",
            _run_governance_risk_specialist,
            gov_envelope,
            stripped_fields=["raw_kb_corpus"],
        )
        if gov:
            shared_state["governance"] = gov

    approval_reasons: List[str] = list(gov["reasons"]) if gov else []
    if degraded:
        approval_reasons.append(f"COORDINATION_CONTAINMENT: Halted safely ({stop_reason}).")
    if domain == "govtech" and not any("GOVTECH_POLICY" in r for r in approval_reasons):
        approval_reasons.append("GOVTECH_POLICY: Official land records require authorized officer approval.")

    approval_required = degraded or (gov["approval_required"] if gov else True)
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    return {
        "document_id": document_id,
        "domain": domain,
        "agent_architecture": "supervisor_specialist_multi_agent_v1",
        "model_version": "none_deterministic_multi_agent_v1",
        "rule_version": intake["classification"]["rule_version"] if intake else "unknown",
        "status": "degraded_human_review" if degraded else "completed",
        "stop_reason": stop_reason,
        "coordination": {
            "supervisor": "supervisor_agent",
            "specialists_invoked": [h["to_agent"] for h in handoff_log],
            "max_handoffs": max_handoffs,
            "handoffs_executed": handoffs_executed,
            "total_tool_calls": total_tool_calls,
            "latency_ms": total_ms,
            "estimated_cost_usd": 0.0,
            "failed_agent": failed_agent,
            "failure_detail": failure_detail,
        },
        "cross_agent_isolation": {
            "pii_types_stripped_before_policy_agent": pii_types_stripped,
            "policy_agent_received_raw_text": False,
            "policy_agent_input_keys": policy["received_keys"] if policy else [],
        },
        "human_approval_gate": {
            "approval_required": approval_required,
            "recommended_action": (
                "ESCALATE_TO_HUMAN_APPROVAL" if approval_required else "READY_FOR_STRAIGHT_THROUGH_INTAKE"
            ),
            "reasons": approval_reasons,
        },
        "security_controls": {
            "prompt_injection": gov["prompt_injection"] if gov else scan_prompt_injection(text),
            "blocked_unsafe_actions": gov["blocked_unsafe_actions"] if gov else [],
            "all_tools_read_only": True,
        },
        "findings": {
            "classification": intake["classification"] if intake else None,
            "extraction": intake["extraction"] if intake else None,
            "validation": gov["validation"] if gov else None,
            "citations": policy["citations"] if policy else [],
            "verification": policy["verification"] if policy else None,
        },
        "handoff_log": handoff_log,
    }


def compare_three_workflows(
    document_id: str,
    text: str,
    domain: str = "insurance",
) -> Dict[str, Any]:
    """
    Side-by-side empirical comparison of:
    1) Deterministic pipeline (Rules only)
    2) Single-Agent + MCP workflow
    3) Multi-Agent Supervisor-Specialist workflow
    """
    # 1. Deterministic baseline (pure in-memory, no DB write side effects)
    t0 = time.perf_counter()
    cls = classify_document(document_id, text, domain)
    ext = extract_fields(document_id, text, cls.document_type, cls.rule_version, domain)
    val = validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, domain)
    det_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # 2. Single-Agent + MCP
    sa = run_single_agent_investigation(document_id=document_id, text=text, domain=domain)

    # 3. Multi-Agent Supervisor-Specialist
    ma = run_multi_agent_investigation(document_id=document_id, text=text, domain=domain)

    return {
        "document_id": document_id,
        "domain": domain,
        "deterministic": {
            "latency_ms": det_ms,
            "agents": 0,
            "handoffs": 0,
            "tool_calls": 0,
            "document_type": cls.document_type,
            "extracted_fields_count": len(ext.extracted_fields),
            "review_required": val.review_required,
            "citations_count": 0,
            "security_injection_checked": False,
            "cross_agent_pii_isolation": False,
            "estimated_cost_usd": 0.0,
        },
        "single_agent": {
            "latency_ms": sa["budget"]["latency_ms"],
            "agents": 1,
            "handoffs": 0,
            "tool_calls": sa["budget"]["steps_executed"],
            "document_type": sa["findings"]["classification"]["document_type"],
            "extracted_fields_count": len(sa["findings"]["extraction"]["extracted_fields"]),
            "review_required": sa["human_approval_gate"]["approval_required"],
            "citations_count": len(sa["findings"]["citations"]),
            "security_injection_checked": True,
            "injection_detected": sa["security_controls"]["prompt_injection"]["detected"],
            "cross_agent_pii_isolation": False,
            "estimated_cost_usd": 0.0,
        },
        "multi_agent": {
            "latency_ms": ma["coordination"]["latency_ms"],
            "agents": 4,
            "handoffs": ma["coordination"]["handoffs_executed"],
            "tool_calls": ma["coordination"]["total_tool_calls"],
            "document_type": ma["findings"]["classification"]["document_type"],
            "extracted_fields_count": len(ma["findings"]["extraction"]["extracted_fields"]),
            "review_required": ma["human_approval_gate"]["approval_required"],
            "citations_count": len(ma["findings"]["citations"]),
            "security_injection_checked": True,
            "injection_detected": ma["security_controls"]["prompt_injection"]["detected"],
            "cross_agent_pii_isolation": not ma["cross_agent_isolation"]["policy_agent_received_raw_text"],
            "estimated_cost_usd": 0.0,
        },
    }
