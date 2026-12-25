"""
Sprint 2 - Increment 1 Builder
Creates the complete FastAPI backend, JSON taxonomy (5 starter categories),
synthetic dataset, SQLite persistence layer, and pytest suite.
Run once: python build_increment1.py
"""
from pathlib import Path

FILES = {
    "backend/requirements.txt": """fastapi==0.115.6
uvicorn==0.34.0
pydantic==2.10.4
pytest==8.3.4
httpx==0.28.1
""",

    "backend/app/__init__.py": "",
    "backend/app/services/__init__.py": "",

    "backend/app/config/insurance_taxonomy_v1.json": """{
  "domain": "insurance",
  "rule_version": "ins-v1.0.0",
  "note": "Proposed synthetic POC taxonomy (5 starter categories). Not official insurer NBS rules.",
  "categories": [
    {
      "category_id": "CAT-01",
      "document_type": "New Business Application",
      "document_subtype": "Submission Intake",
      "description": "Initial insurance proposal or new business submission form.",
      "keywords": ["new business", "application", "proposal", "submission"],
      "required_fields": ["applicant_name", "submission_date", "coverage_type"],
      "optional_fields": ["reference_id", "broker_name"],
      "validation_rules": {
        "submission_date": "date"
      },
      "review_triggers": ["missing_required_field", "ambiguous_classification"]
    },
    {
      "category_id": "CAT-02",
      "document_type": "Policy Document",
      "document_subtype": "Policy Schedule / Terms",
      "description": "Policy renewal schedule, endorsement, or coverage terms.",
      "keywords": ["policy", "renewal", "endorsement", "deductible"],
      "required_fields": ["policy_number", "effective_date"],
      "optional_fields": ["applicant_name", "coverage_type"],
      "validation_rules": {
        "policy_number": "policy_id",
        "effective_date": "date"
      },
      "review_triggers": ["missing_required_field", "invalid_format"]
    },
    {
      "category_id": "CAT-14",
      "document_type": "Medical Report",
      "document_subtype": "Hospital / Billing Summary",
      "description": "Hospital discharge summary, diagnostic invoice, or medical bill.",
      "keywords": ["medical", "hospital", "discharge", "diagnostic", "pharmacy"],
      "required_fields": ["service_date", "provider_name"],
      "optional_fields": ["amount", "claim_reference"],
      "validation_rules": {
        "service_date": "date"
      },
      "review_triggers": ["missing_required_field"]
    },
    {
      "category_id": "CAT-15",
      "document_type": "Claim Form",
      "document_subtype": "First Notice of Loss (FNOL)",
      "description": "Claim notification or loss intake form.",
      "keywords": ["claim", "first notice of loss", "fnol", "loss report"],
      "required_fields": ["claim_reference", "loss_date"],
      "optional_fields": ["policy_number", "amount"],
      "validation_rules": {
        "claim_reference": "claim_id",
        "loss_date": "date"
      },
      "review_triggers": ["missing_required_field", "invalid_format"]
    },
    {
      "category_id": "CAT-20",
      "document_type": "Other / Unclassified",
      "document_subtype": "Manual Triage",
      "description": "Documents without sufficient keyword evidence.",
      "keywords": [],
      "required_fields": [],
      "optional_fields": [],
      "validation_rules": {},
      "review_triggers": ["unclassified_document"]
    }
  ]
}
""",

    "data/synthetic/insurance_samples_v1.json": """[
  {
    "document_id": "DOC-101",
    "domain": "insurance",
    "text": "First Notice of Loss claim CLM-1001 reported on 2026-10-02 for policy POL-5501. Estimated loss INR 25000."
  },
  {
    "document_id": "DOC-102",
    "domain": "insurance",
    "text": "Preliminary claim intake CLM-1002 received without incident date."
  },
  {
    "document_id": "DOC-103",
    "domain": "insurance",
    "text": "Annual motor policy POL-5502 renewal schedule effective 2026-11-01."
  },
  {
    "document_id": "DOC-104",
    "domain": "insurance",
    "text": "New business application submitted by Applicant: Asha Deshmukh on 2026-12-01 for coverage: Commercial Property."
  },
  {
    "document_id": "DOC-105",
    "domain": "insurance",
    "text": "Hospital discharge summary and medical bill from Provider: Sahyadri Synthetic Clinic dated 2026-09-18 amount INR 12400."
  },
  {
    "document_id": "DOC-106",
    "domain": "insurance",
    "text": "Scanned cover sheet received by mailroom with illegible header."
  }
]
""",

    "backend/app/models.py": """from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

DomainType = Literal["insurance", "govtech"]
ReviewStatus = Literal[
    "Pending Review",
    "In Review",
    "Correction Proposed",
    "Approved",
    "Rejected",
    "Needs More Information",
]


class DocumentInput(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)


class ClassificationResult(BaseModel):
    document_id: str
    domain: str
    category_id: str
    document_type: str
    document_subtype: str
    matched_keywords: List[str]
    ambiguous: bool
    result_source: str = "deterministic_rule_baseline"
    rule_version: str
    model_version: Optional[str] = None
    review_recommendation: str


class ExtractionResult(BaseModel):
    document_id: str
    domain: str
    document_type: str
    extracted_fields: Dict[str, Any]
    extraction_source: str = "deterministic_regex_baseline"
    rule_version: str


class ValidationIssue(BaseModel):
    field: str
    code: str
    message: str


class ValidationResult(BaseModel):
    passed: bool
    issues: List[ValidationIssue]
    review_required: bool
    review_reasons: List[str]


class ProcessResponse(BaseModel):
    document_id: str
    domain: str
    rule_version: str
    processing_status: str
    classification: ClassificationResult
    extraction: ExtractionResult
    validation: ValidationResult
    review_id: Optional[str] = None
    review_status: Optional[str] = None
    audit_event_id: str


class ReviewDecisionRequest(BaseModel):
    decision: Literal["Approved", "Rejected", "Correction Proposed", "Needs More Information"]
    reviewer_id: str = Field(default="demo_reviewer_local", min_length=1, max_length=64)
    reason: str = Field(..., min_length=3, max_length=500)
    proposed_corrections: Optional[Dict[str, Any]] = None
""",

    "backend/app/database.py": """import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "doc_intel_local.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            \"\"\"
            CREATE TABLE IF NOT EXISTS documents (
                document_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                document_type TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                validation_json TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            \"\"\"
        )
        conn.execute(
            \"\"\"
            CREATE TABLE IF NOT EXISTS reviews (
                review_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                status TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                original_values_json TEXT NOT NULL,
                corrected_values_json TEXT,
                reviewer_id TEXT,
                decision_reason TEXT,
                decided_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents (document_id)
            )
            \"\"\"
        )
        conn.execute(
            \"\"\"
            CREATE TABLE IF NOT EXISTS audit_events (
                audit_event_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                model_version TEXT,
                created_at TEXT NOT NULL
            )
            \"\"\"
        )
        conn.commit()
""",

    "backend/app/services/classification.py": """import json
from pathlib import Path
from typing import Dict, List

from app.models import ClassificationResult

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "insurance_taxonomy_v1.json"


def load_taxonomy(domain: str = "insurance") -> Dict:
    if domain != "insurance":
        raise ValueError(f"Domain '{domain}' adapter not enabled yet. Use 'insurance' in Increment 1.")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def classify_document(document_id: str, text: str, domain: str = "insurance") -> ClassificationResult:
    taxonomy = load_taxonomy(domain)
    lowered = text.lower()

    matches: List[tuple] = []
    unclassified = None
    for cat in taxonomy["categories"]:
        if cat["category_id"] == "CAT-20":
            unclassified = cat
            continue
        hit_keywords = [kw for kw in cat["keywords"] if kw in lowered]
        if hit_keywords:
            matches.append((cat, hit_keywords))

    if not matches:
        chosen = unclassified
        matched_kw: List[str] = []
        ambiguous = False
        review_rec = "Human Review Required - no recognized category keywords."
    else:
        # Sort by number of keyword hits descending for deterministic selection
        matches.sort(key=lambda item: len(item[1]), reverse=True)
        chosen, matched_kw = matches[0]
        ambiguous = len(matches) > 1
        review_rec = (
            "Human Review Required - multiple categories matched."
            if ambiguous
            else "Proceed to extraction and rule validation."
        )

    return ClassificationResult(
        document_id=document_id,
        domain=domain,
        category_id=chosen["category_id"],
        document_type=chosen["document_type"],
        document_subtype=chosen["document_subtype"],
        matched_keywords=matched_kw,
        ambiguous=ambiguous,
        result_source="deterministic_rule_baseline",
        rule_version=taxonomy["rule_version"],
        model_version=None,
        review_recommendation=review_rec,
    )
""",

    "backend/app/services/extraction.py": """import re
from typing import Any, Dict

from app.models import ExtractionResult

DATE_RE = re.compile(r"\\b(\\d{4}-\\d{2}-\\d{2}|\\d{2}/\\d{2}/\\d{4})\\b")
CLAIM_RE = re.compile(r"\\b(CLM-\\d{3,})\\b", re.IGNORECASE)
POLICY_RE = re.compile(r"\\b(POL-\\d{3,})\\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:INR|USD|\\$)\\s?([0-9,]+(?:\\.\\d{1,2})?)", re.IGNORECASE)
APPLICANT_RE = re.compile(r"Applicant:\\s*([A-Za-z ]+?)(?:\\s+on\\s+|\\s+for\\s+|\\.|,|$)", re.IGNORECASE)
PROVIDER_RE = re.compile(r"Provider:\\s*([A-Za-z ]+?)(?:\\s+dated\\s+|\\s+amount\\s+|\\.|,|$)", re.IGNORECASE)
COVERAGE_RE = re.compile(r"coverage:\\s*([A-Za-z ]+?)(?:\\.|,|$)", re.IGNORECASE)


def extract_fields(
    document_id: str,
    text: str,
    document_type: str,
    rule_version: str,
    domain: str = "insurance",
) -> ExtractionResult:
    fields: Dict[str, Any] = {}

    date_match = DATE_RE.search(text)
    claim_match = CLAIM_RE.search(text)
    policy_match = POLICY_RE.search(text)
    amount_match = AMOUNT_RE.search(text)
    applicant_match = APPLICANT_RE.search(text)
    provider_match = PROVIDER_RE.search(text)
    coverage_match = COVERAGE_RE.search(text)

    if claim_match:
        fields["claim_reference"] = claim_match.group(1).upper()
    if policy_match:
        fields["policy_number"] = policy_match.group(1).upper()
    if amount_match:
        fields["amount"] = amount_match.group(1).replace(",", "")
    if applicant_match:
        fields["applicant_name"] = applicant_match.group(1).strip()
    if provider_match:
        fields["provider_name"] = provider_match.group(1).strip()
    if coverage_match:
        fields["coverage_type"] = coverage_match.group(1).strip()

    if date_match:
        d_val = date_match.group(1)
        if document_type == "Claim Form":
            fields["loss_date"] = d_val
        elif document_type == "Policy Document":
            fields["effective_date"] = d_val
        elif document_type == "New Business Application":
            fields["submission_date"] = d_val
        elif document_type == "Medical Report":
            fields["service_date"] = d_val
        else:
            fields["document_date"] = d_val

    return ExtractionResult(
        document_id=document_id,
        domain=domain,
        document_type=document_type,
        extracted_fields=fields,
        extraction_source="deterministic_regex_baseline",
        rule_version=rule_version,
    )
""",

    "backend/app/services/validation.py": """from typing import Dict, List

from app.models import ValidationIssue, ValidationResult
from app.services.classification import load_taxonomy


def validate_document(
    document_type: str,
    extracted_fields: Dict,
    ambiguous: bool,
    domain: str = "insurance",
) -> ValidationResult:
    taxonomy = load_taxonomy(domain)
    cat_cfg = next(
        (c for c in taxonomy["categories"] if c["document_type"] == document_type),
        None,
    )

    issues: List[ValidationIssue] = []
    reasons: List[str] = []

    if not cat_cfg or cat_cfg["category_id"] == "CAT-20":
        issues.append(
            ValidationIssue(
                field="document_type",
                code="UNCLASSIFIED",
                message="Document could not be confidently classified under baseline rules.",
            )
        )
        reasons.append("Unclassified document requires human triage.")
        return ValidationResult(passed=False, issues=issues, review_required=True, review_reasons=reasons)

    if ambiguous:
        reasons.append("Multiple category keywords matched; verify classification.")

    for req_field in cat_cfg.get("required_fields", []):
        if not extracted_fields.get(req_field):
            issues.append(
                ValidationIssue(
                    field=req_field,
                    code="MISSING_REQUIRED_FIELD",
                    message=f"Required field '{req_field}' is missing.",
                )
            )
            reasons.append(f"Missing required field: {req_field}")

    passed = len(issues) == 0
    review_required = (not passed) or ambiguous

    return ValidationResult(
        passed=passed,
        issues=issues,
        review_required=review_required,
        review_reasons=reasons,
    )
""",

    "backend/app/services/audit.py": """import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database import get_connection


def record_audit_event(
    document_id: str,
    event_type: str,
    actor: str,
    payload: Dict[str, Any],
    rule_version: str,
    model_version: Optional[str] = None,
) -> str:
    event_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            \"\"\"
            INSERT INTO audit_events
            (audit_event_id, document_id, event_type, actor, payload_json, rule_version, model_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            \"\"\",
            (event_id, document_id, event_type, actor, json.dumps(payload), rule_version, model_version, now),
        )
        conn.commit()
    return event_id


def get_audit_history(document_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE document_id = ? ORDER BY created_at ASC",
            (document_id,),
        ).fetchall()
    return [
        {
            "audit_event_id": r["audit_event_id"],
            "document_id": r["document_id"],
            "event_type": r["event_type"],
            "actor": r["actor"],
            "payload": json.loads(r["payload_json"]),
            "rule_version": r["rule_version"],
            "model_version": r["model_version"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]
""",

    "backend/app/services/review.py": """import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database import get_connection
from app.services.audit import record_audit_event

FINAL_DECISIONS = {"Approved", "Rejected"}


def create_review_item(
    document_id: str,
    reasons: List[str],
    original_values: Dict[str, Any],
) -> str:
    review_id = f"REV-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            \"\"\"
            INSERT INTO reviews
            (review_id, document_id, status, reasons_json, original_values_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            \"\"\",
            (review_id, document_id, "Pending Review", json.dumps(reasons), json.dumps(original_values), now),
        )
        conn.commit()
    return review_id


def list_reviews() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM reviews ORDER BY created_at DESC").fetchall()
    return [_format_review(r) for r in rows]


def get_review(review_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
    return _format_review(row) if row else None


def submit_decision(
    review_id: str,
    decision: str,
    reviewer_id: str,
    reason: str,
    proposed_corrections: Optional[Dict[str, Any]],
    rule_version: str = "ins-v1.0.0",
) -> Dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
        if not row:
            raise KeyError(f"Review '{review_id}' not found.")
        if row["status"] in FINAL_DECISIONS:
            raise ValueError(f"Review '{review_id}' already finalized as '{row['status']}'.")

        now = datetime.now(timezone.utc).isoformat()
        corrected_json = (
            json.dumps(proposed_corrections)
            if proposed_corrections is not None
            else row["corrected_values_json"]
        )
        conn.execute(
            \"\"\"
            UPDATE reviews
            SET status = ?, corrected_values_json = ?, reviewer_id = ?, decision_reason = ?, decided_at = ?
            WHERE review_id = ?
            \"\"\",
            (decision, corrected_json, reviewer_id, reason, now, review_id),
        )
        conn.commit()

    audit_id = record_audit_event(
        document_id=row["document_id"],
        event_type="REVIEW_DECISION",
        actor=f"{reviewer_id} (non_authenticated_demo)",
        payload={
            "review_id": review_id,
            "previous_status": row["status"],
            "new_status": decision,
            "reason": reason,
            "original_values": json.loads(row["original_values_json"]),
            "proposed_corrections": proposed_corrections,
        },
        rule_version=rule_version,
    )
    updated = get_review(review_id)
    updated["audit_event_id"] = audit_id
    return updated


def _format_review(row) -> Dict[str, Any]:
    return {
        "review_id": row["review_id"],
        "document_id": row["document_id"],
        "status": row["status"],
        "reasons": json.loads(row["reasons_json"]),
        "original_values": json.loads(row["original_values_json"]),
        "corrected_values": json.loads(row["corrected_values_json"]) if row["corrected_values_json"] else None,
        "reviewer_id": row["reviewer_id"],
        "decision_reason": row["decision_reason"],
        "decided_at": row["decided_at"],
        "created_at": row["created_at"],
    }
""",

    "backend/app/main.py": """import json
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.database import get_connection, init_db
from app.models import DocumentInput, ProcessResponse, ReviewDecisionRequest
from app.services.audit import get_audit_history, record_audit_event
from app.services.classification import classify_document, load_taxonomy
from app.services.extraction import extract_fields
from app.services.review import create_review_item, get_review, list_reviews, submit_decision
from app.services.validation import validate_document

app = FastAPI(
    title="Enterprise Document Intelligence & Human Review API",
    version="2.0.0-increment1",
    description="Local synthetic-data prototype. Rule-based baseline with human-in-the-loop review.",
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
            \"\"\"
            INSERT INTO documents
            (document_id, domain, raw_text, document_type, extracted_json, validation_json, rule_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            \"\"\",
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
""",

    "backend/tests/test_api.py": """import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import DB_PATH, init_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    if DB_PATH.exists():
        os.remove(DB_PATH)
    init_db()
    yield
    if DB_PATH.exists():
        os.remove(DB_PATH)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_categories_loaded():
    r = client.get("/api/v1/categories?domain=insurance")
    assert r.status_code == 200
    assert len(r.json()["categories"]) == 5


def test_process_valid_claim_extracts_and_clears():
    r = client.post(
        "/api/v1/documents/process",
        json={
            "document_id": "T-001",
            "domain": "insurance",
            "text": "First Notice of Loss claim CLM-9001 on 2026-10-05 for policy POL-2001.",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["classification"]["document_type"] == "Claim Form"
    assert body["extraction"]["extracted_fields"]["claim_reference"] == "CLM-9001"
    assert body["validation"]["passed"] is True
    assert body["review_id"] is None


def test_process_claim_missing_date_routes_to_review():
    r = client.post(
        "/api/v1/documents/process",
        json={
            "document_id": "T-002",
            "domain": "insurance",
            "text": "Claim intake CLM-9002 received without date.",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["validation"]["passed"] is False
    assert body["validation"]["review_required"] is True
    assert body["review_id"] is not None


def test_duplicate_document_id_rejected():
    payload = {
        "document_id": "T-DUP",
        "domain": "insurance",
        "text": "Policy POL-1001 renewal effective 2026-11-01.",
    }
    assert client.post("/api/v1/documents/process", json=payload).status_code == 200
    assert client.post("/api/v1/documents/process", json=payload).status_code == 409


def test_review_decision_and_duplicate_decision_guard():
    res = client.post(
        "/api/v1/documents/process",
        json={"document_id": "T-REV", "domain": "insurance", "text": "Unreadable scan sheet."},
    )
    review_id = res.json()["review_id"]
    dec = client.post(
        f"/api/v1/reviews/{review_id}/decision",
        json={
            "decision": "Approved",
            "reviewer_id": "vinay_demo",
            "reason": "Verified manually against intake log.",
            "proposed_corrections": {"document_type": "Policy Document"},
        },
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "Approved"

    # Second final decision must be rejected
    dup = client.post(
        f"/api/v1/reviews/{review_id}/decision",
        json={"decision": "Rejected", "reviewer_id": "vinay_demo", "reason": "Duplicate attempt."},
    )
    assert dup.status_code == 409

    # Audit trail must contain both events
    aud = client.get("/api/v1/audit/T-REV")
    assert aud.status_code == 200
    assert len(aud.json()["events"]) == 2
""",
}

for rel_path, content in FILES.items():
    path = Path(rel_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"Created: {rel_path}")

print("\\nSprint 2 Increment 1 package built successfully.")