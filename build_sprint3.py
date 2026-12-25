"""
Sprint 3 Complete Builder (Options A + B + C)
- Option A: Static/Live FastAPI toggle in frontend (preserves GitHub Pages)
- Option B: AI-ready extraction adapter behind deterministic baseline
- Option C: Sprint 3 architecture, API contract, and business rules docs
- Tests: Adds AI adapter & fallback verification to pytest

Run from repository root:
    python3 build_sprint3.py
"""
from pathlib import Path

FILES = {
    # ------------------------------------------------------------------
    # OPTION B: AI-Ready Extraction Adapter (no paid API key required)
    # ------------------------------------------------------------------
    "backend/app/services/ai_adapter.py": '''from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AIExtractionResponse(BaseModel):
    proposed_category: str
    proposed_subtype: str
    extracted_fields: Dict[str, Any] = Field(default_factory=dict)
    uncertainty_indicator: str  # calibrated qualitative label, never fabricated %
    evidence_references: List[str] = Field(default_factory=list)
    model_version: str
    result_source: str
    review_recommendation: str


class BaseAIAdapter(ABC):
    @abstractmethod
    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        """Return structured AI analysis or None if unavailable."""


class UnavailableAIAdapter(BaseAIAdapter):
    """Default adapter when no external LLM API key is configured."""

    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        return None


def get_ai_adapter(provider: str = "none") -> BaseAIAdapter:
    # Future sprints can plug in local Ollama / Gemini / Claude adapters here
    return UnavailableAIAdapter()


def analyze_with_fallback(
    document_id: str,
    text: str,
    domain: str,
    deterministic_category: str,
    deterministic_subtype: str,
    deterministic_fields: Dict[str, Any],
    provider: str = "none",
) -> AIExtractionResponse:
    adapter = get_ai_adapter(provider)
    ai_result = adapter.analyze(document_id, text, domain)
    if ai_result is not None:
        return ai_result

    evidence = [f"Matched field key: {k}" for k in deterministic_fields.keys()]
    return AIExtractionResponse(
        proposed_category=deterministic_category,
        proposed_subtype=deterministic_subtype,
        extracted_fields=deterministic_fields,
        uncertainty_indicator="uncalibrated_rule_baseline",
        evidence_references=evidence or ["No regex evidence extracted; review raw text."],
        model_version="none_deterministic_fallback",
        result_source="deterministic_rule_baseline_fallback",
        review_recommendation=(
            "Mandatory human review required (GovTech policy)."
            if domain == "govtech"
            else "Review required if validation issues or ambiguity exist."
        ),
    )
''',

    # ------------------------------------------------------------------
    # OPTION A: Update FastAPI main.py with /api/v1/documents/analyze (AI-ready)
    # ------------------------------------------------------------------
    "backend/app/main.py": '''import json
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.database import get_connection, init_db
from app.models import DocumentInput, ProcessResponse, ReviewDecisionRequest
from app.services.ai_adapter import analyze_with_fallback
from app.services.audit import get_audit_history, record_audit_event
from app.services.classification import classify_document, load_taxonomy
from app.services.extraction import extract_fields
from app.services.review import create_review_item, get_review, list_reviews, submit_decision
from app.services.validation import validate_document

app = FastAPI(
    title="Enterprise Document Intelligence & Human Review API",
    version="3.0.0",
    description="Local synthetic-data prototype. Dual-domain (Insurance & GovTech), AI-ready adapter with deterministic fallback.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500", "null"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version, "mode": "local_synthetic_prototype"}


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
    """AI-ready endpoint that falls back cleanly to deterministic baseline when no LLM is configured."""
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


@app.post("/api/v1/documents/process", response_model=ProcessResponse)
def api_process(doc: DocumentInput):
    init_db()
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT document_id FROM documents WHERE document_id = ?",
            (doc.document_id,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"Duplicate document_id '{doc.document_id}'.")

    try:
        cls = classify_document(doc.document_id, doc.text, doc.domain)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ext = extract_fields(doc.document_id, doc.text, cls.document_type, cls.rule_version, doc.domain)
    val = validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, doc.domain)

    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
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
                json.dumps(ext.extracted_fields),
                json.dumps(val.model_dump()),
                cls.rule_version,
                now,
            ),
        )
        conn.commit()

    review_id = None
    review_status = None
    if val.review_required:
        review_id = create_review_item(doc.document_id, val.review_reasons, ext.extracted_fields)
        review_status = "Pending Review"

    audit_id = record_audit_event(
        document_id=doc.document_id,
        event_type="DOCUMENT_PROCESSED",
        actor="system_pipeline",
        payload={
            "category_id": cls.category_id,
            "document_type": cls.document_type,
            "validation_passed": val.passed,
            "review_id": review_id,
        },
        rule_version=cls.rule_version,
    )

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
''',

    # ------------------------------------------------------------------
    # OPTION A: Local Live API Bridge Page (keeps Sprint 1 index.html untouched)
    # ------------------------------------------------------------------
    "api-demo.html": '''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Live Local API Mode — Enterprise Document Intelligence</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; margin: 2rem auto; max-width: 920px; padding: 0 1rem; color: #1e293b; background: #f8fafc; }
    .banner { background: #eff6ff; border-left: 4px solid #2563eb; padding: 0.75rem 1rem; margin-bottom: 1.5rem; font-size: 0.92rem; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1.25rem; margin-bottom: 1.25rem; }
    label { display: block; font-weight: 600; margin-top: 0.75rem; margin-bottom: 0.25rem; }
    input, select, textarea { width: 100%; padding: 0.5rem; border: 1px solid #cbd5e1; border-radius: 6px; box-sizing: border-box; font-family: inherit; }
    button { margin-top: 1rem; padding: 0.6rem 1.2rem; background: #0f172a; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }
    button:hover { background: #334155; }
    pre { background: #0f172a; color: #e2e8f0; padding: 1rem; border-radius: 6px; overflow-x: auto; font-size: 0.85rem; }
    a { color: #2563eb; }
  </style>
</head>
<body>
  <h1>Live Local FastAPI Bridge (Sprint 3)</h1>
  <div class="banner">
    <strong>Local Demo Mode:</strong> Connects to <code>http://127.0.0.1:8000</code> (start FastAPI locally first).
    For the static GitHub Pages demo, return to <a href="index.html">index.html</a>.
    Synthetic data only — never enter confidential or real personal records.
  </div>

  <div class="card">
    <h2>Process Document via FastAPI</h2>
    <label for="apiBase">API Base URL</label>
    <input id="apiBase" value="http://127.0.0.1:8000" />

    <label for="docId">Document ID</label>
    <input id="docId" value="LIVE-UI-001" />

    <label for="domain">Domain</label>
    <select id="domain">
      <option value="insurance">Insurance (20 categories — ins-v2.0.0)</option>
      <option value="govtech">GovTech Maharashtra 7/12 &amp; Ferfar (gov-mh-v1.0.0)</option>
    </select>

    <label for="docText">Document Text (English or Marathi Unicode)</label>
    <textarea id="docText" rows="4">First Notice of Loss claim CLM-5001 reported on 2026-12-25.</textarea>

    <button id="processBtn">Run /api/v1/documents/process</button>
    <button id="analyzeBtn" style="background:#2563eb;">Run /api/v1/documents/analyze (AI-Ready)</button>
  </div>

  <div class="card">
    <h2>API Response</h2>
    <pre id="output">Click a button above to call your local FastAPI backend.</pre>
  </div>

  <script>
    async function callApi(endpoint) {
      const base = document.getElementById("apiBase").value.replace(/\\/$/, "");
      const payload = {
        document_id: document.getElementById("docId").value.trim(),
        domain: document.getElementById("domain").value,
        text: document.getElementById("docText").value.trim()
      };
      const out = document.getElementById("output");
      out.textContent = "Calling " + base + endpoint + " ...";
      try {
        const res = await fetch(base + endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        out.textContent = "HTTP " + res.status + "\\n" + JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = "Connection failed. Is FastAPI running at " + base + "?\\n" + err;
      }
    }
    document.getElementById("processBtn").addEventListener("click", () => callApi("/api/v1/documents/process"));
    document.getElementById("analyzeBtn").addEventListener("click", () => callApi("/api/v1/documents/analyze"));
  </script>
</body>
</html>
''',

    # ------------------------------------------------------------------
    # OPTION C: Sprint 3 Architecture, API Contract & Business Rules Docs
    # ------------------------------------------------------------------
    "docs/architecture/sprint3-architecture.md": '''# Sprint 3 Architecture: AI-Ready & Dual-Mode Integration

## Overview
Sprint 3 extends the dual-domain (Insurance & GovTech) FastAPI backend with:
1. **Static vs. Live API separation:** GitHub Pages serves `index.html` (zero-backend demo) while `api-demo.html` connects locally to FastAPI (`http://127.0.0.1:8000`).
2. **Pluggable AI Adapter (`backend/app/services/ai_adapter.py`):** Defines a provider-agnostic interface returning structured fields, qualitative uncertainty indicators (no fabricated percentages), evidence references, and model versions.
3. **Explicit Fallback:** When no LLM API key is configured, `UnavailableAIAdapter` triggers the deterministic rule baseline and labels `result_source = "deterministic_rule_baseline_fallback"`.

## Security Boundaries
- Review mutation endpoints (`POST /api/v1/reviews/{review_id}/decision`) are intended for **local execution only** until authentication and RBAC are added.
- Official GovTech land records (7/12, Ferfar) are never auto-modified; human review is mandatory.
- Synthetic data only.
''',

    "docs/architecture/api-contract.md": '''# API Contract (v3.0.0)

| Method | Endpoint | Request Body | Response / Status |
|---|---|---|---|
| `GET` | `/health` | None | `200` `{ status, version, mode }` |
| `GET` | `/api/v1/categories?domain=insurance\\|govtech` | Query param | `200` versioned JSON taxonomy |
| `POST` | `/api/v1/documents/classify` | `DocumentInput` | `200` `ClassificationResult` |
| `POST` | `/api/v1/documents/extract` | `DocumentInput` | `200` `ExtractionResult` |
| `POST` | `/api/v1/documents/analyze` | `DocumentInput` | `200` `AIExtractionResponse` (uses deterministic fallback when AI unavailable) |
| `POST` | `/api/v1/documents/process` | `DocumentInput` | `200` `ProcessResponse` (`409` on duplicate `document_id`) |
| `GET` | `/api/v1/reviews` | None | `200` list of review records |
| `GET` | `/api/v1/reviews/{review_id}` | Path param | `200` review record (`404` if missing) |
| `POST` | `/api/v1/reviews/{review_id}/decision` | `ReviewDecisionRequest` | `200` updated review + `audit_event_id` (`409` on duplicate final decision) |
| `GET` | `/api/v1/audit/{document_id}` | Path param | `200` immutable audit event list |
''',

    "docs/governance/business-rules.md": '''# Business Rules Catalogue (v2.0 / GovTech v1.0)

## Insurance Domain (`ins-v2.0.0`)
- **20 proposed categories** (`CAT-01` through `CAT-20`), stored in `backend/app/config/insurance_taxonomy_v1.json`.
- **Ambiguity Guard:** Documents matching keywords from more than one category are automatically flagged `ambiguous = true` and routed to Human Review.
- **Required Field Validation:** Missing required fields (e.g., `claim_reference` or `loss_date` on `Claim Form`) fail validation and generate a `Pending Review` item.

## GovTech Maharashtra Domain (`gov-mh-v1.0.0`)
- Supports **English and Marathi Unicode** labels (`जिल्हा`, `तालुका`, `गाव`, `गट क्रमांक`, `फेरफार क्रमांक`).
- **Mandatory Human-in-the-Loop Policy:** Every GovTech document sets `review_required = true` regardless of validation pass/fail. Official 7/12 records are never auto-modified.

## Audit & Integrity Rules
- Duplicate `document_id` submissions return HTTP `409 Conflict`.
- Duplicate final review decisions (`Approved` / `Rejected`) return HTTP `409 Conflict`.
- Original extracted values are preserved alongside proposed corrections inside `reviews` and `audit_events`.
''',
}

for rel_path, content in FILES.items():
    path = Path(rel_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"Created/Updated: {rel_path}")

# Append AI fallback endpoint test to backend/tests/test_api.py
test_path = Path("backend/tests/test_api.py")
txt = test_path.read_text(encoding="utf-8")
if "test_analyze_ai_ready_fallback" not in txt:
    extra = '''

def test_analyze_ai_ready_fallback():
    r = client.post(
        "/api/v1/documents/analyze",
        json={
            "document_id": "AI-T01",
            "domain": "insurance",
            "text": "First Notice of Loss claim CLM-8888 reported on 2026-12-25.",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["proposed_category"] == "Claim Form"
    assert body["result_source"] == "deterministic_rule_baseline_fallback"
    assert body["model_version"] == "none_deterministic_fallback"
'''
    test_path.write_text(txt + extra, encoding="utf-8")
    print("Added test_analyze_ai_ready_fallback to backend/tests/test_api.py")

print("\\nSprint 3 complete builder (Options A + B + C) executed successfully.")