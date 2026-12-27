# Sprint 1: API Foundation, Contracts, Persistence & Governance

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified against uploaded `README.md`, `PROJECT_STATUS.md`, `backend/requirements.txt`, and `backend/app/main.py` (`v8.0.0` codebase containing Sprint 1 foundations). Secondary modules (`app/database.py`, `app/models.py`, `backend/tests/test_api.py`) are referenced via verified imports and `PROJECT_STATUS.md` reports.

## 1. Sprint Objective

Establish a deterministic, contract-enforced backend API foundation capable of ingesting synthetic Insurance and Maharashtra GovTech documents, validating payloads via strict schemas, persisting records in local SQLite, serving versioned domain taxonomies, rejecting duplicate document IDs (`409 Conflict`), and exposing a health check for operational verification.

## 2. Business Problem

Enterprise document workflows in **Insurance FNOL** and **Maharashtra GovTech (7/12 & Ferfar)** fail when intake is ad-hoc (emails, shared folders, unvalidated forms):

* Malformed payloads silently corrupt downstream records.
* Re-submitted documents create duplicate claims or conflicting land-mutation entries.
* Operations and audit teams have no consistent API contract, health signal, or versioned taxonomy (`ins-v1.0.0`, `gov-mh-v1.0.0`) to govern what document types are valid.

Sprint 1 solves the **intake reliability and contract-governance problem** before any OCR, RAG, or AI model is introduced.

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 FastAPI

* **What is it?** A modern Python web framework built on ASGI (Starlette) and Pydantic for building typed REST APIs with automatic OpenAPI/Swagger documentation.
* **Why is it needed?** Enterprise AI services must expose clean HTTP contracts to UIs, workflow engines, and test suites with minimal boilerplate.
* **How does it work?** Route decorators (`@app.get`, `@app.post`) bind URL paths to Python functions, automatically parsing JSON bodies, validating types, and serializing responses.
* **Where is it used in our project?** `backend/app/main.py` initializes `app = FastAPI(title=..., version="8.0.0", lifespan=lifespan)` and registers all `/health` and `/api/v1/*` routes.
* **Which library implements it?** `fastapi==0.115.6` served by `uvicorn==0.34.0` (verified in `backend/requirements.txt`).
* **What alternatives exist?** Flask (WSGI, manual validation/docs), Django REST Framework (heavier batteries-included ORM), Express/NestJS (Node.js).
* **What are the trade-offs?** FastAPI gives native async support, automatic `/docs` Swagger UI, and Pydantic enforcement, but does not include a built-in ORM or admin panel like Django.
* **How is it tested?** Via `pytest` + `httpx` (ASGI `TestClient`) calling endpoints directly without needing a live network port.
* **What are the security implications?** Exposing `/docs` publicly reveals API contracts; CORS (`CORSMiddleware`) must restrict origins (`_build_cors_origins()` explicitly blocks wildcard `"*"`).
* **How would I explain it to a client?** *"FastAPI is the standardized front door to our document engine—it enforces strict input rules and automatically publishes live technical documentation for your integration teams."*

### 3.2 REST APIs

* **What is it?** Representational State Transfer—a stateless HTTP architectural style using standard verbs (`GET`, `POST`) and resource-oriented URLs.
* **Why is it needed?** Decouples the frontend demo (`api-demo.html`, GitHub Pages, Hugging Face Gradio) from backend processing logic.
* **How does it work?** Clients send HTTP requests (e.g., `GET /api/v1/categories?domain=insurance`, `POST /api/v1/documents/process`) and receive deterministic JSON payloads + HTTP status codes.
* **Where is it used in our project?** All `/api/v1/...` routes in `backend/app/main.py`.
* **Which library implements it?** `fastapi==0.115.6` + `uvicorn==0.34.0`.
* **What alternatives exist?** GraphQL (flexible queries, higher complexity), gRPC (high-throughput binary RPC, less browser-friendly).
* **What are the trade-offs?** REST is universally understood by enterprise IT teams and API gateways, though less efficient than gRPC for massive binary streaming.
* **How is it tested?** Automated HTTP contract tests in `backend/tests/test_api.py` (reported passing in `PROJECT_STATUS.md`).
* **What are the security implications?** Statelessness means every production request must carry authentication/authorization tokens (`AUTH-01`—currently an open production blocker).
* **How would I explain it to a client?** *"REST APIs let your existing policy or land-record systems talk to our engine using the same standard web protocol your teams already manage."*

### 3.3 Pydantic

* **What is it?** A Python data-validation and serialization library powered by type hints.
* **Why is it needed?** Prevents invalid, missing, or wrong-type fields from entering the classification, extraction, or database layers.
* **How does it work?** Incoming JSON is parsed into typed models (e.g., `DocumentInput`), and outgoing payloads are validated against `response_model=ProcessResponse` before returning to the caller.
* **Where is it used in our project?** Imported in `backend/app/main.py` from `app.models` (`DocumentInput`, `ProcessResponse`, `ReviewDecisionRequest`, etc.) and serialized via `val.model_dump()`.
* **Which library implements it?** `pydantic==2.10.4` (verified in `backend/requirements.txt`).
* **What alternatives exist?** Marshmallow, Python `dataclasses` (no runtime validation), Cerberus, JSON Schema.
* **What are the trade-offs?** Pydantic v2 (Rust core) is fast and deeply integrated with FastAPI, though strict schema enforcement requires disciplined API versioning when fields change.
* **How is it tested?** Submitting invalid payloads to endpoints and asserting `422 Unprocessable Entity` responses.
* **What are the security implications?** Acts as the first defense against malformed inputs and type-confusion bugs, though it does **not** replace content-level security (e.g., prompt-injection or malware scanning).
* **How would I explain it to a client?** *"Pydantic is an automated quality inspector at the API gate—if a required field is missing or formatted wrong, it rejects the request immediately before bad data touches the database."*

### 3.4 SQLite

* **What is it?** A lightweight, file-based, serverless relational SQL database embedded directly in Python's standard library (`sqlite3`).
* **Why is it needed?** Provides durable local persistence for processed documents, review queues, and audit logs with zero external database setup.
* **How does it work?** `init_db()` creates required tables on startup; `get_connection()` opens a connection, executes parameterized SQL (`INSERT INTO documents ... VALUES (?, ?, ...)`), commits, and closes in a `finally:` block.
* **Where is it used in our project?** `backend/app/main.py` calls `init_db()`, `get_connection()`, and `prune_old_records()` from `app.database`.
* **Which library implements it?** Python 3.12 standard library `sqlite3` (no external pip dependency required).
* **What alternatives exist?** PostgreSQL, Google Cloud AlloyDB, SQL Server, Oracle.
* **What are the trade-offs?** Zero-ops and ideal for local/synthetic PoVs; **not** suitable for high-concurrency enterprise production or immutable WORM audit storage (`DATA-01` blocker).
* **How is it tested?** Running `init_db()`, inserting synthetic documents, querying duplicates, and verifying persistence in `pytest`.
* **What are the security implications?** Parameterized queries (`?` placeholders in `main.py`) prevent SQL injection, but local SQLite lacks enterprise RBAC, encryption-at-rest management, and tamper-evident WORM audit logs.
* **How would I explain it to a client?** *"We use SQLite as a self-contained local vault for this proof of value; for a live pilot, we swap it cleanly for managed PostgreSQL with immutable audit storage."*

### 3.5 HTTP Status Codes

* **What is it?** Standardized 3-digit codes signaling whether an API request succeeded, failed due to client error, or failed due to server error.
* **Why is it needed?** Downstream systems and UIs rely on machine-readable status codes—not just human text—to decide whether to retry, alert, or halt.
* **How does it work?** FastAPI returns `200 OK` by default and raises `HTTPException(status_code=...)` for controlled failure states.
* **Where is it used in our project?** Verified in `backend/app/main.py`:
  * `200 OK` — `/health`, `/api/v1/categories`, successful processing.
  * `400 Bad Request` — unsupported domain or `ValueError` during classification/extraction.
  * `403 Forbidden` — unauthorized write tool call in MCP gateway (added in Sprint 6).
  * `404 Not Found` — missing `review_id`.
  * `409 Conflict` — duplicate `document_id` in `_process_document()` or already-finalized review decision.
  * `413 Payload Too Large` — upload exceeding `MAX_UPLOAD_BYTES` (10 MB).
  * `429 Too Many Requests` — public demo rate limit exceeded.
  * `500 Internal Server Error` — unhandled tool execution failure.
* **Which library implements it?** `fastapi.HTTPException` and `fastapi.responses.JSONResponse`.
* **What alternatives exist?** Returning `200 OK` with `{ "error": true }` in JSON (anti-pattern that breaks API gateways and monitoring).
* **What are the trade-offs?** Strict status codes require explicit exception mapping in every route, but dramatically improve observability and client integration reliability.
* **How is it tested?** Asserting exact `response.status_code` values in `pytest` (e.g., `409` on duplicate ID, `400` on invalid domain).
* **What are the security implications?** Error messages should be clear enough for callers without leaking internal stack traces or database internals.
* **How would I explain it to a client?** *"Every outcome has a clear, industry-standard signal—for example, `409 Conflict` guarantees a duplicate claim is rejected cleanly instead of being paid twice."*

### 3.6 Application Lifecycle (ASGI Lifespan)

* **What is it?** Controlled startup and shutdown hooks managed by the ASGI server (`uvicorn`) before serving traffic and before terminating.
* **Why is it needed?** Ensures database tables and core dependencies are initialized once at startup rather than failing on the first user request.
* **How does it work?** An `@asynccontextmanager async def lifespan(app: FastAPI):` function runs startup logic (`init_db()`), yields control while the app serves requests, and runs cleanup after `yield`.
* **Where is it used in our project?** Verified in `backend/app/main.py` (`lifespan` passed to `FastAPI(..., lifespan=lifespan)`). *(Note: `PROJECT_STATUS.md` records ASGI lifespan modernization in Sprint 3, replacing deprecated `@app.on_event("startup")`.)*
* **Which library implements it?** Python `contextlib.asynccontextmanager` + FastAPI/Starlette ASGI lifespan protocol.
* **What alternatives exist?** Legacy `@app.on_event("startup")` (deprecated in modern FastAPI), manual startup scripts.
* **What are the trade-offs?** Slightly more boilerplate than `@app.on_event`, but guarantees deterministic resource teardown and clean `TestClient` lifecycle execution.
* **How is it tested?** Using FastAPI/Starlette `TestClient(app)` as a context manager (`with TestClient(app) as client:`) to trigger lifespan events.
* **What are the security implications?** Prevents race conditions or uninitialized security/database states during cold starts.
* **How would I explain it to a client?** *"Application lifecycle hooks ensure the engine runs its pre-flight checklist—initializing storage and rules—before accepting a single business document."*

### 3.7 Duplicate ID Handling (Idempotency / Conflict Guard)

* **What is it?** Checking whether a `document_id` already exists in persistence before processing and rejecting repeats with `HTTP 409 Conflict`.
* **Why is it needed?** In Insurance FNOL and GovTech mutation desks, accidental double-clicks or upstream retries can create duplicate claim payouts or conflicting land records.
* **How does it work?** In `_process_document()` (`backend/app/main.py`), before classification or insertion, the engine queries `SELECT document_id FROM documents WHERE document_id = ?` and raises `HTTPException(status_code=409, detail=f"Duplicate document_id '{doc.document_id}'.")` if found.
* **Where is it used in our project?** `_process_document()` in `backend/app/main.py` (shared by both `/api/v1/documents/process` and `/api/v1/documents/upload`).
* **Which library implements it?** `sqlite3` query + `fastapi.HTTPException(status_code=409)`.
* **What alternatives exist?** Upsert (`INSERT OR REPLACE`—dangerous for audit trails), returning cached idempotent response (`Idempotency-Key` header), database-level `UNIQUE` constraint catch.
* **What are the trade-offs?** Explicit pre-check gives a clean `409` error before wasting OCR/classification compute, though under high concurrency a database `PRIMARY KEY / UNIQUE` constraint is also required to prevent check-then-act race conditions.
* **How is it tested?** Submitting the same `document_id` twice to `/api/v1/documents/process` and asserting `200` on the first call and `409` on the second.
* **What are the security implications?** Prevents replay-based state corruption and duplicate audit entries.
* **How would I explain it to a client?** *"If the same claim or land-record ID is submitted twice, the system refuses to overwrite or duplicate it and returns a clear `409 Conflict` alert."*

### 3.8 Automated Testing

* **What is it?** Repeatable, code-driven verification of API contracts, status codes, persistence, and edge cases.
* **Why is it needed?** Ensures that adding Sprint 2–8 features (OCR, RAG, Agents, LLMOps) never silently breaks Sprint 1 foundations.
* **How does it work?** `pytest` discovers `test_*.py` suites, sends synthetic HTTP requests via `httpx` / FastAPI `TestClient`, and asserts exact status codes and JSON fields.
* **Where is it used in our project?** `backend/tests/test_api.py` (reported in `PROJECT_STATUS.md`; full suite now reported at `55/55` tests passing + `15/15` CI gates in `README.md`).
* **Which library implements it?** `pytest==8.3.4` and `httpx==0.28.1` (verified in `backend/requirements.txt`).
* **What alternatives exist?** Python `unittest` (more verbose), Postman/Newman (external GUI/CLI), Robot Framework.
* **What are the trade-offs?** `pytest` + `httpx` runs in milliseconds locally and in GitHub Actions CI, though synthetic tests only verify known scenarios—not real-world production edge cases.
* **How is it tested?** Executed via `python -m pytest -v` and enforced in `.github/workflows/ci_regression_gate.yml`.
* **What are the security implications?** Regression tests lock security controls (like duplicate rejection, domain allowlists, and `403`/`413`/`429` guards) so future refactors cannot accidentally remove them.
* **How would I explain it to a client?** *"Every change is gated by automated tests—before any new feature is accepted, the system proves all foundational rules still pass."*

## 4. Simple Explanation (Level 1 — Non-Technical)

Think of Sprint 1 as building the **reception desk and filing cabinet** of a claims office before hiring specialist analysts. Every incoming document must fill out a standard cover sheet (**Pydantic**), get checked for duplicates so the same claim isn't filed twice (**409 Conflict**), be logged into a structured cabinet (**SQLite**), and follow an approved list of document types (**versioned taxonomies**). A simple status board (**`/health`**) tells managers the office is open.

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 1 establishes the **API Control Plane and Data Contract Boundary**. By separating transport (`FastAPI`), schema enforcement (`Pydantic`), domain configuration (`insurance_taxonomy_v1.json` / `govtech_taxonomy_v1.json`), and local persistence (`SQLite`), the architecture achieves **domain portability** (Insurance and Maharashtra GovTech share the same core intake contract) and **governed extensibility** (Sprints 2–8 plug into `_process_document()` and `/api/v1/*` without breaking existing clients).

## 6. Developer Explanation (Level 3 — Engineering)

`backend/app/main.py` instantiates an ASGI `FastAPI` app with an `@asynccontextmanager` `lifespan` hook calling `init_db()`. Requests pass through CORS (`_build_cors_origins()`) and HTTP middleware (`trace_rate_limit_and_telemetry_middleware`, added in Sprint 8) before hitting typed route handlers. `_process_document()` enforces duplicate-ID rejection (`SELECT document_id FROM documents WHERE document_id = ?` → `HTTPException(409)`), executes parameterized `INSERT INTO documents`, and returns a Pydantic-validated `ProcessResponse`.

## 7. Main Architecture (Sprint 1 Foundation)

![Sprint 1 Main Architecture — API Foundation & Governance Boundary](assets/sprint1_architecture.png)

*Editable Mermaid Source:*

```mermaid
flowchart LR
    Client["Client / Swagger UI / api-demo.html"] -->|"HTTP GET/POST JSON"| CORS["CORS & ASGI Entry<br/>(FastAPI + Uvicorn)"]
    CORS -->|"GET /health"| Health["Health Handler<br/>200 OK + version"]
    CORS -->|"GET /api/v1/categories"| Tax["Taxonomy Loader<br/>ins-v1.0.0 / gov-mh-v1.0.0"]
    CORS -->|"POST /api/v1/documents/process"| Schema["Pydantic Validation<br/>DocumentInput"]
    Schema -->|"Valid"| DupCheck{"Duplicate ID Check<br/>SQLite SELECT"}
    DupCheck -->|"Exists"| Err409["HTTP 409 Conflict"]
    DupCheck -->|"New"| Persist["SQLite INSERT<br/>documents table"]
    Persist --> Resp["ProcessResponse<br/>200 OK JSON"]
```

## 8. Data Flow & Swimlane (`POST /api/v1/documents/process` — Sprint 1 Core Path)

![Sprint 1 Request Data Flow & Swimlane](assets/sprint1_swimlane.png)

*Editable Mermaid Source:*

```mermaid
sequenceDiagram
    autonumber
    participant C as Client / Caller
    participant API as FastAPI (main.py)
    participant P as Pydantic (DocumentInput)
    participant DB as SQLite (app.database)

    C->>API: POST /api/v1/documents/process (JSON)
    API->>P: Validate schema & required fields
    alt Invalid Payload
        P-->>C: 422 Unprocessable Entity
    else Valid Payload
        API->>DB: init_db() & SELECT document_id WHERE document_id = ?
        alt Duplicate Found
            DB-->>API: Row exists
            API-->>C: 409 Conflict (Duplicate document_id)
        else New Document
            Note over API: (Sprint 2+ Classification, Extraction, Validation, Review & Audit)
            API->>DB: INSERT INTO documents (..., rule_version, created_at)
            DB-->>API: Commit OK
            API-->>C: 200 OK (ProcessResponse)
        end
    end
```

## 9. Code Structure (Verified from `main.py` & `README.md`)

```text
enterprise-document-intelligence-lab/
├── README.md                                  # Verified: Live links, architecture, API map
├── PROJECT_STATUS.md                          # Verified: Sprint 1–8 tracker & readiness boundary
├── docs/
│   └── learning/
│       ├── sprint-01-api-foundation.md        # This knowledge base document
│       └── assets/
│           ├── sprint1_architecture.png       # Visual architecture diagram
│           └── sprint1_swimlane.png           # Visual request swimlane diagram
└── backend/
    ├── requirements.txt                       # Verified: Pinned core + OCR dependencies
    ├── app/
    │   ├── main.py                            # Verified: FastAPI app, lifespan, CORS, routes, 409 guard
    │   ├── database.py                        # Referenced via import: init_db, get_connection, prune_old_records
    │   ├── models.py                          # Referenced via import: DocumentInput, ProcessResponse, etc.
    │   ├── config/
    │   │   ├── insurance_taxonomy_v1.json     # Referenced in README.md (ins-v1.0.0)
    │   │   └── govtech_taxonomy_v1.json       # Referenced in README.md (gov-mh-v1.0.0)
    │   └── services/                          # Referenced via imports (classification, extraction, validation, etc.)
    └── tests/
        └── test_api.py                        # Reported in PROJECT_STATUS.md (Sprint 1–3 baseline tests)
```

## 10. Important Files & Functions (Verified in `backend/app/main.py`)

* `lifespan(app: FastAPI)` — ASGI startup hook calling `init_db()`.
* `_build_cors_origins()` — Explicit allowlist of local dev origins and `https://svina0.github.io`, filtering out wildcard `"*"`.
* `health()` (`GET /health`) — Returns `{"status": "ok", "version": app.version, "mode": "synthetic_public_demo_ready"}`.
* `get_categories(domain: str = "insurance")` (`GET /api/v1/categories`) — Loads versioned domain taxonomy; returns `400` on invalid domain.
* `_process_document(doc: DocumentInput, ...)` — Core intake orchestrator performing SQLite duplicate check (`409`), persistence (`INSERT INTO documents`), and response assembly (`ProcessResponse`).
* `api_process(doc: DocumentInput, request: Request)` (`POST /api/v1/documents/process`) — Public REST entry point for JSON document processing.

## 11. Libraries & Their Significance (`backend/requirements.txt` — Verified)

| Library & Pin | Sprint 1 Role | Significance |
| :--- | :--- | :--- |
| `fastapi==0.115.6` | REST API framework | Typed routing, automatic OpenAPI `/docs`, ASGI lifespan |
| `uvicorn==0.34.0` | ASGI web server | Runs FastAPI locally and in Docker containers |
| `pydantic==2.10.4` | Schema validation | Enforces `DocumentInput` and `ProcessResponse` contracts |
| `pytest==8.3.4` | Test runner | Executes automated regression and contract tests |
| `httpx==0.28.1` | HTTP test client | Powers FastAPI `TestClient` requests during `pytest` |
| *`sqlite3` (stdlib)* | Local database | Zero-config relational storage for PoV persistence |

*(Note: `pypdf`, `pillow`, `pytesseract`, and `python-multipart` in `requirements.txt` were added in Sprint 4 for file upload and OCR.)*

## 12. Implementation Sequence

1. Pin core dependencies (`fastapi`, `uvicorn`, `pydantic`, `pytest`, `httpx`) in `backend/requirements.txt`.
2. Define versioned domain taxonomies (`ins-v1.0.0`, `gov-mh-v1.0.0`) as external JSON config files.
3. Implement SQLite schema initialization (`init_db`) and connection helpers (`app/database.py`).
4. Define strict Pydantic request/response models (`DocumentInput`, `ProcessResponse` in `app/models.py`).
5. Build `backend/app/main.py` with FastAPI app, ASGI `lifespan`, CORS allowlist, `/health`, `/api/v1/categories`, and duplicate-protected `/api/v1/documents/process`.
6. Write automated API tests (`test_api.py`) verifying `200`, `400`, `409`, and `422` behaviors.

## 13. Integration Points

* **Upstream Clients:** `api-demo.html` (served at `GET /`), GitHub Pages static POC (`https://svina0.github.io`), Swagger UI (`/docs`), and Hugging Face Gradio Space.
* **Downstream Internal Services:** `_process_document()` integrates directly with Sprint 2+ services (`classify_document`, `extract_fields`, `validate_document`, `create_review_item`, `record_audit_event`) and `app.database`.

## 14. Challenges & Root Causes

* **Deprecated Startup Hooks:** Early FastAPI apps often used `@app.on_event("startup")`, which caused deprecation warnings and inconsistent test teardown; resolved via ASGI `@asynccontextmanager lifespan` (logged in Sprint 3 in `PROJECT_STATUS.md`).
* **Cross-Origin Browser Calls:** Calling local FastAPI from GitHub Pages or local static servers fails without explicit CORS headers; resolved via `_build_cors_origins()` with wildcard `"*"` explicitly blocked.
* **Duplicate Submission Risk:** Without an explicit `SELECT` guard, re-posting a `document_id` could fail with an unhandled SQLite integrity error (`500`) instead of a clean client-actionable `409 Conflict`.

## 15. Design Decisions & Alternatives

* **Decision 1 — FastAPI + Pydantic over Flask:** Chosen for native schema validation, automatic `/docs`, and ASGI async readiness (needed later for streaming file uploads in Sprint 4).
* **Decision 2 — SQLite over PostgreSQL for PoV:** Chosen for zero-infrastructure reproducibility on Windows laptops, CI runners, and Hugging Face Spaces. *Reconsideration trigger:* Any real-world pilot requires managed PostgreSQL + WORM audit storage (`DATA-01`).
* **Decision 3 — External JSON Taxonomies (`ins-v1.0.0`, `gov-mh-v1.0.0`):** Chosen over hardcoded Python dictionaries so domain rules are versioned, inspectable, and portable across Insurance and GovTech.

## 16. Testing & Actual Results

* **Verified vs. Reported Boundary:**
  * *Verified in `backend/requirements.txt`:* `pytest==8.3.4` and `httpx==0.28.1` are pinned.
  * *Reported in `PROJECT_STATUS.md` & `README.md`:* Sprint 1–3 baseline `test_api.py` passed (`10/10` at Sprint 3); full suite currently reported at `55/55` pytest passing and `15/15` CI governance gates green.
  * *Not directly inspected in this turn:* Individual test assertions inside `backend/tests/test_api.py`.

## 17. Security & Governance Controls

* **Verified Controls in `main.py`:**
  * Parameterized SQLite queries (`?` placeholders) mitigating SQL injection.
  * Strict CORS origin allowlist explicitly rejecting wildcard `"*"`.
  * Explicit domain validation (`ALLOWED_DOMAINS = {"insurance", "govtech"}`) and `400`/`409` fail-closed responses.
  * Synthetic-only disclosure in `FastAPI(description=...)` and `/health` (`mode: "synthetic_public_demo_ready"`).
* **Open Production Blockers (Documented in `PROJECT_STATUS.md` & `README.md`):**
  * `AUTH-01` (No OIDC/RBAC authentication on endpoints)
  * `NET-01` (No enterprise TLS/WAF termination)
  * `DATA-01` (SQLite instead of managed DB + immutable WORM audit)

## 18. Known Limitations

* **Check-Then-Act Concurrency:** Checking `SELECT document_id` and then running `INSERT` in two separate SQLite connections works for single-user PoVs, but under concurrent multi-worker production traffic requires a database `UNIQUE` constraint catch or transactional lock.
* **No Authentication (`AUTH-01`):** Any caller with network access can invoke `/api/v1/documents/process` or `/api/v1/categories`.
* **Local File Persistence (`DATA-01`):** SQLite is ephemeral in containerized cloud sandboxes and unsuitable for regulated multi-tenant production.

## 19. Business Value

* **Zero-Cost Extensibility:** The exact same Sprint 1 API contract (`DocumentInput` → `_process_document()` → `ProcessResponse`) carried the project cleanly all the way to Sprint 8 (`v8.0.0`) without a rewrite.
* **Duplicate Prevention:** Eliminates accidental double-processing of Insurance claims or GovTech mutation requests at the intake gate.
* **Audit-Ready Taxonomies:** Versioning rules (`ins-v1.0.0`, `gov-mh-v1.0.0`) ensures every processed document can be traced back to the exact taxonomy active on that date.

## 20. Client Explanation (Executive & Operations)

*"Before we added OCR, search, or AI agents, we built a strict, contract-governed front door. Every document is validated against a schema, checked against duplicates so nothing is processed twice, tagged with an exact rule version, and stored cleanly. It runs locally on SQLite for this synthetic proof of value, and its API contracts are already structured to plug into your enterprise authentication and PostgreSQL database for a live pilot."*

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **Why did you build a deterministic REST API and SQLite foundation in Sprint 1 before touching any LLM or OCR?** *(Tests governance-first engineering vs. demo-driven hype.)*
2. **Why return `409 Conflict` for duplicate document IDs instead of silently overwriting or returning `200 OK`?** *(Tests idempotency, audit integrity, and financial/GovTech risk awareness.)*
3. **What breaks first if you take your Sprint 1 SQLite + FastAPI foundation into a 500-user insurance production environment?** *(Tests concurrency, `DATA-01`, `AUTH-01`, and `NET-01` production readiness.)*

## 22. Lessons Learned

* **Contracts Outlive Models:** AI models and OCR engines changed across Sprints 3–8, but Sprint 1's clean Pydantic + REST contract remained stable throughout.
* **Explicit Honesty Builds Trust:** Declaring `production_ready=False` and logging `AUTH-01` / `DATA-01` from day one prevents stakeholder misalignment.

## 23. Evidence References

* **Verified Directly:** `README.md`, `PROJECT_STATUS.md`, `backend/requirements.txt`, `backend/app/main.py` (`v8.0.0`).
* **Reported (Prior Chat & `PROJECT_STATUS.md`):** `backend/tests/test_api.py`, `55/55` pytest passing, `15/15` CI gates, `origin/main @ 2bc16d0`.