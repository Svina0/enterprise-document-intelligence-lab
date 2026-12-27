from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from app.database import get_connection, init_db, prune_old_records
from app.models import (
    AgentInvestigateRequest,
    DocumentInput,
    GroundedAnalyzeRequest,
    MCPToolCallRequest,
    MultiAgentInvestigateRequest,
    ProcessResponse,
    RAGRetrieveRequest,
    ReviewDecisionRequest,
    WorkflowCompareRequest,
)
from app.services.ai_adapter import analyze_with_fallback
from app.services.audit import get_audit_history, record_audit_event
from app.services.classification import classify_document, load_taxonomy
from app.services.extraction import extract_fields
from app.services.ingestion import (
    MAX_UPLOAD_BYTES,
    UploadTooLargeError,
    extract_document_from_upload,
)
from app.services.mcp_gateway import DEFAULT_MCP_GATEWAY, ToolAuthorizationError, ToolExecutionError
from app.services.multi_agent import compare_three_workflows, run_multi_agent_investigation
from app.services.observability import (
    evaluate_operational_drift,
    get_operational_metrics,
    get_pilot_readiness_status,
    get_version_manifest,
    record_telemetry_event,
)
from app.services.rag import analyze_document_grounded, retrieve_hybrid
from app.services.rate_limit import RATE_LIMITER, get_rate_limit
from app.services.review import create_review_item, get_review, list_reviews, submit_decision
from app.services.single_agent import run_single_agent_investigation
from app.services.validation import validate_document

ALLOWED_DOMAINS = {"insurance", "govtech"}
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEMO_HTML_PATH = REPO_ROOT / "api-demo.html"


def _build_cors_origins() -> List[str]:
    origins = [
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "https://svina0.github.io",
    ]
    extra = os.getenv("CORS_ALLOW_ORIGINS", "")
    for item in extra.split(","):
        cleaned = item.strip().rstrip("/")
        if cleaned and cleaned != "*" and cleaned not in origins:
            origins.append(cleaned)
    return origins


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Enterprise Document Intelligence & Human Review API",
    version="8.0.0",
    description="Synthetic-data prototype. Dual-domain (Insurance & GovTech), hardened OCR, hybrid RAG, MCP single-agent, governed multi-agent, and LLMOps telemetry.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("X-Forwarded-For")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def trace_rate_limit_and_telemetry_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id") or f"TRC-{uuid.uuid4().hex[:12].upper()}"
    request.state.trace_id = trace_id
    t0 = time.perf_counter()

    path = request.url.path
    if path.startswith("/api/v1/") and not path.startswith("/api/v1/ops/"):
        ip = _client_ip(request)
        if path == "/api/v1/documents/upload":
            limit = get_rate_limit("RATE_LIMIT_UPLOAD_PER_MIN", 15)
            allowed, retry_after = RATE_LIMITER.check(ip, "upload", limit=limit)
        else:
            limit = get_rate_limit("RATE_LIMIT_API_PER_MIN", 120)
            allowed, retry_after = RATE_LIMITER.check(ip, "api", limit=limit)

        if not allowed:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Rate limit exceeded for public demo ({limit}/min). Retry in {retry_after}s.",
                    "trace_id": trace_id,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-Trace-Id": trace_id,
                    "X-Process-Time-Ms": str(latency_ms),
                },
            )

    response = await call_next(request)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Process-Time-Ms"] = str(latency_ms)

    if path.startswith("/api/v1/") and not path.startswith("/api/v1/ops/"):
        try:
            record_telemetry_event(
                trace_id=trace_id,
                endpoint=path,
                method=request.method,
                status_code=response.status_code,
                latency_ms=latency_ms,
                estimated_cost_usd=0.0,
            )
        except Exception:
            pass
    return response


def _process_document(
    doc: DocumentInput,
    ingestion_metadata: Optional[Dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> ProcessResponse:
    init_db()
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT document_id FROM documents WHERE document_id = ?",
            (doc.document_id,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"Duplicate document_id '{doc.document_id}'.")
    finally:
        conn.close()

    try:
        cls = classify_document(doc.document_id, doc.text, doc.domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ext = extract_fields(doc.document_id, doc.text, cls.document_type, cls.rule_version, doc.domain)
    val = validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, doc.domain)

    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO documents
            (document_id, domain, raw_text, document_type, extracted_json, validation_json, rule_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.document_id,
                doc.domain,
                doc.text,
                cls.document_type,
                json.dumps(ext.extracted_fields, ensure_ascii=False),
                json.dumps(val.model_dump(), ensure_ascii=False),
                cls.rule_version,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    review_id = None
    review_status = None
    if val.review_required:
        review_id = create_review_item(doc.document_id, val.review_reasons, ext.extracted_fields)
        review_status = "Pending Review"

    audit_payload: Dict[str, Any] = {
        "category_id": cls.category_id,
        "document_type": cls.document_type,
        "validation_passed": val.passed,
        "review_id": review_id,
    }
    if trace_id:
        audit_payload["trace_id"] = trace_id
    if ingestion_metadata:
        audit_payload["ingestion"] = ingestion_metadata

    audit_id = record_audit_event(
        document_id=doc.document_id,
        event_type="DOCUMENT_PROCESSED",
        actor="system_pipeline",
        payload=audit_payload,
        rule_version=cls.rule_version,
    )

    prune_old_records()

    return ProcessResponse(
        document_id=doc.document_id,
        domain=doc.domain,
        rule_version=cls.rule_version,
        processing_status="processed",
        classification=cls,
        extraction=ext,
        validation=val,
        review_id=review_id,
        review_status=review_status,
        audit_event_id=audit_id,
        ingestion_metadata=ingestion_metadata,
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/demo", response_class=HTMLResponse, include_in_schema=False)
def serve_live_demo_ui():
    if DEMO_HTML_PATH.exists():
        return HTMLResponse(content=DEMO_HTML_PATH.read_text(encoding="utf-8"))
    return HTMLResponse(
        content="<h1>Enterprise Document Intelligence API v8.0.0</h1><p>Open <a href='/docs'>/docs</a> for interactive API documentation.</p>"
    )


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version, "mode": "synthetic_public_demo_ready"}


@app.get("/api/v1/ops/versions")
def api_ops_versions():
    return get_version_manifest(api_version=app.version)


@app.get("/api/v1/ops/metrics")
def api_ops_metrics():
    return get_operational_metrics()


@app.get("/api/v1/ops/drift")
def api_ops_drift(min_samples: int = 3):
    return evaluate_operational_drift(min_samples=max(1, min_samples))


@app.get("/api/v1/ops/readiness")
def api_ops_readiness():
    return get_pilot_readiness_status()


@app.get("/api/v1/categories")
def get_categories(domain: str = "insurance"):
    try:
        return load_taxonomy(domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/documents/classify")
def api_classify(doc: DocumentInput):
    try:
        return classify_document(doc.document_id, doc.text, doc.domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/documents/extract")
def api_extract(doc: DocumentInput):
    try:
        cls = classify_document(doc.document_id, doc.text, doc.domain)
        return extract_fields(doc.document_id, doc.text, cls.document_type, cls.rule_version, doc.domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/documents/analyze")
def api_analyze(doc: DocumentInput):
    try:
        cls = classify_document(doc.document_id, doc.text, doc.domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ext = extract_fields(doc.document_id, doc.text, cls.document_type, cls.rule_version, doc.domain)
    return analyze_with_fallback(
        document_id=doc.document_id,
        text=doc.text,
        domain=doc.domain,
        deterministic_category=cls.document_type,
        deterministic_subtype=cls.document_subtype,
        deterministic_fields=ext.extracted_fields,
    )


@app.post("/api/v1/rag/retrieve")
def api_rag_retrieve(req: RAGRetrieveRequest):
    try:
        return retrieve_hybrid(query=req.query, domain=req.domain, top_k=req.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/documents/analyze-grounded")
def api_analyze_grounded(req: GroundedAnalyzeRequest, request: Request):
    init_db()
    try:
        result = analyze_document_grounded(
            document_id=req.document_id,
            text=req.text,
            domain=req.domain,
            top_k=req.top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    trace_id = getattr(request.state, "trace_id", None)
    audit_id = record_audit_event(
        document_id=req.document_id,
        event_type="GROUNDED_ANALYSIS_COMPLETED",
        actor="rag_pipeline_v1",
        payload={
            "trace_id": trace_id,
            "document_type": result["classification"]["document_type"],
            "cited_chunks": [c["chunk_id"] for c in result["grounded_guidance"]],
            "groundedness_score": result["verification"]["groundedness_score"],
            "citation_accuracy": result["verification"]["citation_accuracy"],
            "prompt_injection_detected": result["security_controls"]["prompt_injection"]["detected"],
            "pii_redacted_types": result["security_controls"]["pii_redacted_types"],
            "review_required": result["validation"]["review_required"],
        },
        rule_version=result["rule_version"],
        model_version=result["model_version"],
    )
    result["audit_event_id"] = audit_id
    result["trace_id"] = trace_id
    return result


@app.get("/api/v1/mcp/tools")
def api_mcp_list_tools():
    return {"protocol": "mcp-readonly-v1", "tools": DEFAULT_MCP_GATEWAY.list_tools()}


@app.post("/api/v1/mcp/call")
def api_mcp_call(req: MCPToolCallRequest):
    try:
        return DEFAULT_MCP_GATEWAY.call_tool(
            tool_name=req.tool_name,
            arguments=req.arguments,
            caller=req.caller,
        )
    except ToolAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ToolExecutionError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/agent/investigate")
def api_agent_investigate(req: AgentInvestigateRequest, request: Request):
    init_db()
    result = run_single_agent_investigation(
        document_id=req.document_id,
        text=req.text,
        domain=req.domain,
        max_steps=req.max_steps,
        timeout_seconds=req.timeout_seconds,
        top_k=req.top_k,
    )
    trace_id = getattr(request.state, "trace_id", None)
    audit_id = record_audit_event(
        document_id=req.document_id,
        event_type="AGENT_INVESTIGATION_COMPLETED",
        actor="single_agent_mcp_v1",
        payload={
            "trace_id": trace_id,
            "status": result["status"],
            "stop_reason": result["stop_reason"],
            "steps_executed": result["budget"]["steps_executed"],
            "max_steps": result["budget"]["max_steps"],
            "approval_required": result["human_approval_gate"]["approval_required"],
            "prompt_injection_detected": result["security_controls"]["prompt_injection"]["detected"],
            "blocked_unsafe_actions": [b["attempted_tool"] for b in result["security_controls"]["blocked_unsafe_actions"]],
            "tool_trace": result["tool_call_trace"],
        },
        rule_version=result["rule_version"],
        model_version=result["model_version"],
    )
    result["audit_event_id"] = audit_id
    result["trace_id"] = trace_id
    return result


@app.post("/api/v1/multi-agent/investigate")
def api_multi_agent_investigate(req: MultiAgentInvestigateRequest, request: Request):
    init_db()
    result = run_multi_agent_investigation(
        document_id=req.document_id,
        text=req.text,
        domain=req.domain,
        max_handoffs=req.max_handoffs,
        top_k=req.top_k,
    )
    trace_id = getattr(request.state, "trace_id", None)
    audit_id = record_audit_event(
        document_id=req.document_id,
        event_type="MULTI_AGENT_INVESTIGATION_COMPLETED",
        actor="supervisor_agent_v1",
        payload={
            "trace_id": trace_id,
            "status": result["status"],
            "stop_reason": result["stop_reason"],
            "handoffs_executed": result["coordination"]["handoffs_executed"],
            "specialists_invoked": result["coordination"]["specialists_invoked"],
            "failed_agent": result["coordination"]["failed_agent"],
            "approval_required": result["human_approval_gate"]["approval_required"],
            "policy_agent_received_raw_text": result["cross_agent_isolation"]["policy_agent_received_raw_text"],
        },
        rule_version=result["rule_version"],
        model_version=result["model_version"],
    )
    result["audit_event_id"] = audit_id
    result["trace_id"] = trace_id
    return result


@app.post("/api/v1/workflows/compare")
def api_workflows_compare(req: WorkflowCompareRequest):
    init_db()
    return compare_three_workflows(
        document_id=req.document_id,
        text=req.text,
        domain=req.domain,
    )


@app.post("/api/v1/documents/process", response_model=ProcessResponse)
def api_process(doc: DocumentInput, request: Request):
    return _process_document(doc, trace_id=getattr(request.state, "trace_id", None))


@app.post("/api/v1/documents/upload", response_model=ProcessResponse)
async def api_upload(
    request: Request,
    document_id: str = Form(...),
    domain: str = Form("insurance"),
    file: UploadFile = File(...),
):
    if domain not in ALLOWED_DOMAINS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported domain '{domain}'. Available: {sorted(ALLOWED_DOMAINS)}",
        )

    chunks = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    content = b"".join(chunks)

    try:
        ingested = extract_document_from_upload(
            filename=file.filename or "",
            content=content,
            domain=domain,
        )
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return _process_document(
        DocumentInput(
            document_id=document_id,
            domain=domain,
            text=ingested["text"],
        ),
        ingestion_metadata=ingested["metadata"],
        trace_id=getattr(request.state, "trace_id", None),
    )


@app.get("/api/v1/reviews")
def api_list_reviews():
    return {"reviews": list_reviews()}


@app.get("/api/v1/reviews/{review_id}")
def api_get_review(review_id: str):
    item = get_review(review_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found.")
    return item


@app.post("/api/v1/reviews/{review_id}/decision")
def api_review_decision(review_id: str, req: ReviewDecisionRequest):
    try:
        return submit_decision(
            review_id=review_id,
            decision=req.decision,
            reviewer_id=req.reviewer_id,
            reason=req.reason,
            proposed_corrections=req.proposed_corrections,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/v1/audit/{document_id}")
def api_get_audit(document_id: str):
    return {"document_id": document_id, "events": get_audit_history(document_id)}
