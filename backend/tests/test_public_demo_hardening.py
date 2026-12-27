import sys
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import clear_all_tables, get_connection
from app.main import app
from app.services.rate_limit import RATE_LIMITER

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state():
    clear_all_tables()
    RATE_LIMITER.reset()
    yield
    RATE_LIMITER.reset()


def test_root_serves_upgraded_v8_live_demo_ui():
    r = client.get("/")
    assert r.status_code == 200
    assert "v8.0.0" in r.text
    assert "Synthetic Proof-of-Value Only" in r.text
    assert "/api/v1/workflows/compare" in r.text


def test_cors_allows_github_pages_and_blocks_unknown_origin():
    ok = client.options(
        "/api/v1/documents/process",
        headers={"Origin": "https://svina0.github.io", "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == "https://svina0.github.io"

    bad = client.options(
        "/api/v1/documents/process",
        headers={"Origin": "https://evil-phishing-site.example", "Access-Control-Request-Method": "POST"},
    )
    assert bad.headers.get("access-control-allow-origin") is None


def test_upload_rate_limiter_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_UPLOAD_PER_MIN", "2")
    RATE_LIMITER.reset()
    payload = b"First Notice of Loss claim CLM-5001 reported on 2026-12-15."

    r1 = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "RL-1", "domain": "insurance"},
        files={"file": ("a.txt", payload, "text/plain")},
    )
    r2 = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "RL-2", "domain": "insurance"},
        files={"file": ("b.txt", payload, "text/plain")},
    )
    r3 = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "RL-3", "domain": "insurance"},
        files={"file": ("c.txt", payload, "text/plain")},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1


def test_auto_prune_keeps_public_demo_storage_bounded(monkeypatch):
    monkeypatch.setenv("MAX_DEMO_DOCUMENTS", "2")
    for i in range(4):
        r = client.post(
            "/api/v1/documents/process",
            json={"document_id": f"PRUNE-{i}", "domain": "insurance", "text": "Unreadable scan sheet."},
        )
        assert r.status_code == 200

    conn = get_connection()
    try:
        doc_count = conn.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]
        rev_count = conn.execute("SELECT COUNT(*) AS c FROM reviews").fetchone()["c"]
    finally:
        conn.close()
    assert doc_count == 2
    assert rev_count == 2


def test_public_demo_defaults_to_zero_cost_when_no_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.get("/api/v1/ops/versions")
    assert r.status_code == 200
    assert r.json()["live_llm_configured"] is False
    assert r.json()["active_llm_model"] == "none_deterministic_fallback"
