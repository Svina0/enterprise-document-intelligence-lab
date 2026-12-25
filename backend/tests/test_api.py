import os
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
    for _ in range(2):
        if DB_PATH.exists():
            try:
                os.remove(DB_PATH)
            except PermissionError:
                pass
    init_db()
    yield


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
            "text": "First Notice of Loss claim CLM-9001 reported on 2026-10-05.",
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


def test_govtech_marathi_ferfar_extraction():
    r = client.post(
        "/api/v1/documents/process",
        json={
            "document_id": "GOV-T01",
            "domain": "govtech",
            "text": "फेरफार अर्ज. जिल्हा: सातारा, तालुका: कराड, गाव: विंग, गट क्रमांक: 221, फेरफार क्रमांक: FER-908, तारीख: 2026-12-10.",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["classification"]["document_type"] == "Ferfar / Mutation Application"
    assert body["extraction"]["extracted_fields"]["district"] == "सातारा"
    assert body["extraction"]["extracted_fields"]["mutation_ref"] == "FER-908"
    assert body["validation"]["review_required"] is True
    assert body["review_id"] is not None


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


def test_audit_001_govtech_review_decision_preserves_rule_version():
    res = client.post(
        "/api/v1/documents/process",
        json={
            "document_id": "GOV-AUD-001",
            "domain": "govtech",
            "text": "फेरफार अर्ज. जिल्हा: सातारा, तालुका: कराड, गाव: विंग, गट क्रमांक: 221, फेरफार क्रमांक: FER-909, तारीख: 2026-12-10.",
        },
    )
    assert res.status_code == 200
    body = res.json()
    expected_rule_version = body["rule_version"]
    review_id = body["review_id"]
    assert review_id is not None

    dec = client.post(
        f"/api/v1/reviews/{review_id}/decision",
        json={
            "decision": "Approved",
            "reviewer_id": "vinay_demo",
            "reason": "Verified Marathi mutation record.",
        },
    )
    assert dec.status_code == 200

    aud = client.get("/api/v1/audit/GOV-AUD-001")
    assert aud.status_code == 200
    events = aud.json()["events"]
    assert len(events) == 2
    decision_event = next(e for e in events if e["event_type"] == "REVIEW_DECISION")
    assert decision_event["rule_version"] == expected_rule_version
    assert decision_event["rule_version"] != "ins-v1.0.0"


def test_extract_001_insurance_pattern_variants():
    r = client.post(
        "/api/v1/documents/extract",
        json={
            "document_id": "EXT-001",
            "domain": "insurance",
            "text": (
                "Policy Schedule POL12345. "
                "Applicant Name: Jaya Deshmukh, "
                "Coverage Type: Comprehensive Motor, "
                "Effective 25-12-2026."
            ),
        },
    )
    assert r.status_code == 200
    fields = r.json()["extracted_fields"]
    assert fields["policy_number"] == "POL12345"
    assert fields["applicant_name"] == "Jaya Deshmukh"
    assert fields["coverage_type"] == "Comprehensive Motor"
    assert fields["effective_date"] == "25-12-2026"