# Enterprise Document Intelligence & Human Review Engine

An independent, modular **Proof of Value (PoV)** demonstrating governed, explainable document triage, structured field extraction, validation, human-in-the-loop review, and immutable audit logging across multiple domains (**Insurance** and **GovTech**).

- **Live Browser POC (Sprint 1 — Static):** https://svina0.github.io/enterprise-document-intelligence-lab/
- **Local Live API Bridge (Sprint 3):** `api-demo.html` (connects to local FastAPI)
- **Backend API (Sprints 2–3 — Local FastAPI):** `backend/app/main.py` (`v3.0.0`)
- **Automated Tests:** `pytest` — **8 passed** (verified locally on synthetic data)

> **Data & Governance Notice:** This repository uses **100% synthetic data** only. It contains no real customer, policyholder, or citizen land records, and no official government or insurer production rules.

---

## Architecture (Dual-Domain Pipeline)

```text
Document Intake
   -> Classification (deterministic rule baseline, AI-ready interface)
      -> Structured Field Extraction (English + Marathi Unicode)
         -> Business Rule Validation (versioned JSON config)
            -> Human Review Queue (mandatory for exceptions & GovTech)
               -> Immutable Audit Trail (SQLite)
```

### Supported Domains
| Domain | Config File | Rule Version | Scope |
|---|---|---|---|
| **Insurance** | `backend/app/config/insurance_taxonomy_v1.json` | `ins-v2.0.0` | 20 proposed categories (`CAT-01` to `CAT-20`), New Business & Claims triage |
| **GovTech (Maharashtra)** | `backend/app/config/govtech_taxonomy_v1.json` | `gov-mh-v1.0.0` | 7/12 Extract, Ferfar / Mutation Application, Sale Deed, Correction Request (Marathi Unicode supported; **never auto-modifies official records**) |

---

## API Endpoints (`backend/app/main.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Health check and active version |
| `GET` | `/api/v1/categories?domain=insurance\|govtech` | Inspect versioned domain taxonomy |
| `POST` | `/api/v1/documents/classify` | Classify a document |
| `POST` | `/api/v1/documents/extract` | Extract structured fields |
| `POST` | `/api/v1/documents/analyze` | AI-ready extraction adapter with explicit deterministic fallback |
| `POST` | `/api/v1/documents/process` | Full end-to-end pipeline (persists to SQLite, routes review, writes audit event) |
| `GET` | `/api/v1/reviews` | List all human review items |
| `GET` | `/api/v1/reviews/{review_id}` | Inspect single review item |
| `POST` | `/api/v1/reviews/{review_id}/decision` | Submit reviewer decision (guards against duplicate final decisions) |
| `GET` | `/api/v1/audit/{document_id}` | Retrieve immutable audit trail |

---

## Run Locally

### Linux / GitHub Codespaces
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -v
python -m uvicorn app.main:app --reload
```

### Windows Command Prompt
```cmd
cd backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -v
python -m uvicorn app.main:app --reload
```

Open **`http://127.0.0.1:8000/docs`** for interactive Swagger UI, or open **`api-demo.html`** locally while FastAPI is running.

---

## Documentation (`docs/`)
- `docs/discovery/problem-statement.md` & `stakeholder-map.md`
- `docs/architecture/solution-overview.md`, `sprint3-architecture.md`, & `api-contract.md`
- `docs/testing/test-cases.md`
- `docs/governance/risks-and-limitations.md` & `business-rules.md`
- `docs/consulting/executive-brief.md`

---

## Sprint Summary
- **Sprint 1 (Complete):** Zero-dependency browser POC deployed on GitHub Pages + executive documentation pack.
- **Sprint 2 (Complete):** Modular FastAPI backend, SQLite persistence, audit trail, 20-category insurance taxonomy, GovTech Maharashtra 7/12 & Ferfar adapter (Marathi Unicode), and 7 passing `pytest` integration tests.
- **Sprint 3 (Complete):** AI-ready extraction adapter (`backend/app/services/ai_adapter.py`) with explicit deterministic fallback, `/api/v1/documents/analyze` endpoint, local live API bridge (`api-demo.html`), architecture/API/business-rules docs, and **8 passing** `pytest` tests.