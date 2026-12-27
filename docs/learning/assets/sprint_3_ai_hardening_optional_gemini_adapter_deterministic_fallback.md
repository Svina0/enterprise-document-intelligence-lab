# Sprint 3: AI Hardening, Optional Gemini Adapter, Deterministic Fallback & Lifecycle Modernization

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified directly against uploaded `backend/app/services/ai_adapter.py`, `backend/app/database.py`, `backend/app/models.py`, `backend/tests/test_api.py`, `backend/app/services/review.py`, `backend/app/services/extraction.py`, `backend/app/main.py`, `README.md`, and `PROJECT_STATUS.md` (Sprint 3 baseline commit `de4bb76`).

## 1. Sprint Objective

Harden the deterministic Sprint 1–2 platform so it is **AI-ready without becoming AI-dependent**:

1. Introduce an **optional, vendor-decoupled AI Adapter** (`BaseAIAdapter` → `GeminiAIAdapter` / `UnavailableAIAdapter`) with structured JSON output enforcement.
2. Guarantee a **zero-cost deterministic fallback** (`analyze_with_fallback`) whenever no LLM API key is configured.
3. Modernize FastAPI startup with an **ASGI `lifespan` hook** (`init_db()`).
4. Close two verified governance and extraction defects: **`AUDIT-001`** (preserving `rule_version` on GovTech review decisions) and **`EXTRACT-001`** (handling Insurance regex pattern variants).
5. Lock all 10 foundational behaviors behind an automated **`10/10` `pytest` regression suite** (`backend/tests/test_api.py`).

## 2. Business Problem

When enterprises introduce generative AI into regulated Insurance and GovTech workflows, four failure modes immediately block CIO/CISO sign-off:

* **Vendor & API Lock-In:** Hardcoding an LLM SDK directly inside API routes makes it impossible to swap models or run offline/air-gapped demos.
* **Uncontrolled Cloud Spend & Outage Fragility:** If the system requires a live LLM API key just to boot or run tests, CI pipelines incur unpredictable token costs and fail whenever external APIs are unavailable.
* **Broken Audit Lineage Across Async Reviews (`AUDIT-001`):** When a GovTech officer approves a Marathi Ferfar hours after intake, defaulting the audit event to `"ins-v1.0.0"` or `"unknown"` corrupts regulatory provenance.
* **Real-World Format Drift (`EXTRACT-001`):** Insurance documents vary (`POL12345` without a hyphen, `Applicant Name:` vs. `Applicant:`, `25-12-2026` DD-MM-YYYY dates), causing brittle Sprint 2 regexes to miss fields.

Sprint 3 solves these operational hardening gaps before OCR, RAG, or Agents are introduced.

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 Adapter & Null-Object Patterns for Optional AI (`ai_adapter.py`)

* **What is it?** An object-oriented abstraction (`BaseAIAdapter` ABC) with two concrete implementations: `GeminiAIAdapter` (calls live Gemini) and `UnavailableAIAdapter` (returns `None` cleanly).
* **Why is it needed?** Decouples core business routes (`/api/v1/documents/analyze`) from any specific LLM vendor and allows `$0.00` offline execution.
* **How does it work?** `get_ai_adapter(provider="auto")` checks `os.getenv("GEMINI_API_KEY")`. If absent, it returns `UnavailableAIAdapter()`, which returns `None`, triggering `analyze_with_fallback()` to return the deterministic baseline wrapped in `AIExtractionResponse`.
* **Where is it used in our project?** `backend/app/services/ai_adapter.py`, invoked by `POST /api/v1/documents/analyze` in `backend/app/main.py`.
* **Which library implements it?** Python `abc.ABC`, `os.getenv`, `pydantic.BaseModel`, and lazy-imported `google.genai`.
* **What alternatives exist?** LiteLLM, LangChain `BaseChatModel`, direct `httpx` REST calls.
* **What are the trade-offs?** Zero heavy framework bloat and clean testability; however, adding new providers (e.g., Anthropic, local Ollama) requires writing a small adapter subclass.
* **How is it tested?** Verified in `test_api.py :: test_analyze_ai_ready_fallback()` asserting `result_source == "deterministic_rule_baseline_fallback"` and `model_version == "none_deterministic_fallback"`.
* **What are the security implications?** Lazy-importing `google.genai` only when `GEMINI_API_KEY` is present prevents accidental network egress in air-gapped or `$0.00`-locked environments.
* **How would I explain it to a client?** *"We built a plug-in socket for AI models rather than wiring one vendor into the walls. If your security policy requires running offline—or if a cloud AI is turned off—the engine automatically falls back to our deterministic rules."*

### 3.2 Structured LLM Output Enforcement (`AIExtractionOutput`)

* **What is it?** Constraining an LLM to return strictly valid JSON matching a Pydantic schema (`AIExtractionOutput.model_json_schema()`) rather than free-form prose.
* **Why is it needed?** Downstream validation, SQLite storage, and UIs break when an LLM returns conversational text like *"Sure, here is the policy number..."*.
* **How does it work?** `analyze_with_gemini()` passes `response_format={"type": "text", "mime_type": "application/json", "schema": AIExtractionOutput.model_json_schema()}` to `client.interactions.create(...)` and validates the response via `AIExtractionOutput.model_validate_json(interaction.output_text)`.
* **Where is it used in our project?** `backend/app/services/ai_adapter.py` (`AIExtractionOutput`, `analyze_with_gemini`).
* **Which library implements it?** `pydantic==2.10.4` + `google.genai` (optional runtime dependency).
* **What alternatives exist?** Regex parsing of LLM markdown blocks (fragile), Instructor library, OpenAI Structured Outputs.
* **What are the trade-offs?** Guarantees schema-compliant JSON and explicit `confidence_note`, though structured schemas still cannot prevent semantic hallucination (which is why Sprint 5 RAG + citations are needed).
* **How is it tested?** Contract schema defined and validated via Pydantic; live Gemini execution is intentionally bypassed in CI (`$0.00` lock).
* **What are the security implications?** System instruction explicitly states `"Extract only facts present in the text. Never invent missing values."`—helpful, but not a security boundary against prompt injection (addressed in Sprint 5).
* **How would I explain it to a client?** *"When an AI model is enabled, it isn't allowed to write free-form essays—it must fill out an exact digital form that our validator checks automatically."*

### 3.3 Deterministic Fallback & Provenance Tagging (`analyze_with_fallback`)

* **What is it?** A fail-safe orchestration wrapper that always returns a uniform `AIExtractionResponse`—whether sourced from Gemini or from the deterministic rule baseline—while explicitly tagging `result_source`, `model_version`, and `uncertainty_indicator`.
* **Why is it needed?** Prevents callers from needing two different response parsers and ensures auditors always know whether a result came from a rule engine or a probabilistic LLM.
* **How does it work?** `main.py :: api_analyze()` runs `classify_document()` and `extract_fields()` first, then passes those deterministic results into `analyze_with_fallback()`. If `adapter.analyze()` returns `None`, it returns `model_version="none_deterministic_fallback"`, `result_source="deterministic_rule_baseline_fallback"`, and `uncertainty_indicator="uncalibrated_rule_baseline"`.
* **Where is it used in our project?** `backend/app/services/ai_adapter.py` and `POST /api/v1/documents/analyze` in `main.py`.
* **Which library implements it?** Pure Python + Pydantic `AIExtractionResponse`.
* **What alternatives exist?** Returning HTTP `503 Service Unavailable` when LLM is unconfigured.
* **What are the trade-offs?** Guarantees 100% uptime and `$0.00` CI/demo operation; trade-off is that `api_analyze()` always pays the sub-millisecond cost of running deterministic rules first.
* **How is it tested?** Verified by `test_analyze_ai_ready_fallback()` in `test_api.py`.
* **What are the security implications?** Honest provenance tagging (`uncalibrated_rule_baseline`) prevents downstream users from mistaking a rule fallback for an LLM-verified analysis.
* **How would I explain it to a client?** *"The system never goes dark if an AI service is disabled. It seamlessly falls back to our deterministic rules and stamps the output clearly so auditors always know what produced the answer."*

### 3.4 Relational Integrity & Test Isolation (`database.py`)

* **What is it?** Enforcing SQLite foreign-key constraints (`PRAGMA foreign_keys = ON;`), bounded demo storage (`prune_old_records`), and FK-safe table cleanup (`clear_all_tables`).
* **Why is it needed?** SQLite disables foreign keys by default! Without `PRAGMA foreign_keys = ON;`, orphan rows in `reviews` could reference non-existent `documents`.
* **How does it work?** `get_connection()` sets `sqlite3.Row` and executes `PRAGMA foreign_keys = ON;` on every connection. `init_db()` creates four tables (`documents`, `reviews` with `FOREIGN KEY (document_id)`, `audit_events`, `telemetry_events`). `prune_old_records()` deletes child `reviews` before parent `documents` to respect FK integrity.
* **Where is it used in our project?** `backend/app/database.py`, called by `main.py`, `review.py`, `audit.py`, and `test_api.py`.
* **Which library implements it?** Python standard library `sqlite3` + `pathlib.Path`.
* **What alternatives exist?** SQLAlchemy + Alembic migrations, PostgreSQL (`DATA-01`).
* **What are the trade-offs?** Zero ORM overhead and full SQL transparency; requires manual `DELETE` ordering (`reviews` before `documents`) and manual schema migrations.
* **How is it tested?** Every test in `test_api.py` runs an `autouse=True` `clean_db` fixture resetting SQLite before each test case.
* **What are the security implications?** Parameterized queries (`?`) across all queries; `prune_old_records()` prevents disk-exhaustion DoS in the public Hugging Face demo.
* **How would I explain it to a client?** *"We enforce strict database relationships so no human review ticket can ever be orphaned from its source document, and we bound local storage cleanly for public sandboxes."*

### 3.5 Defect-Driven Hardening (`AUDIT-001` & `EXTRACT-001`)

* **What is it?** Targeted regression fixes verified by dedicated, named unit tests (`test_audit_001_*`, `test_extract_001_*`).
* **Why is it needed?** Proves disciplined engineering maturity: when a governance or extraction bug is found, you fix the root cause and lock a permanent regression test so it can never return.
* **How does it work?**
  * **`AUDIT-001`:** `review.py :: submit_decision()` queries `SELECT rule_version FROM documents WHERE document_id = ?` so GovTech `REVIEW_DECISION` audit events preserve `gov-mh-v1.0.0` instead of defaulting to Insurance.
  * **`EXTRACT-001`:** `extraction.py` supports optional hyphens in IDs (`POL12345` via `POL[-\s]?\d{3,}`), `Applicant Name:`, `Coverage Type:`, and `DD-MM-YYYY` dates (`25-12-2026`).
* **Where is it used in our project?** `review.py`, `extraction.py`, and `backend/tests/test_api.py`.
* **Which library implements it?** Python `re`, `sqlite3`, `pytest==8.3.4`.
* **What alternatives exist?** Ad-hoc manual spot-checking (prone to silent regressions).
* **What are the trade-offs?** Slight upfront effort to write named defect tests pays back permanently across Sprints 4–8 CI runs.
* **How is it tested?** Directly verified in `test_api.py` lines 142–188 (`test_audit_001_govtech_review_decision_preserves_rule_version` and `test_extract_001_insurance_pattern_variants`).
* **What are the security implications?** `AUDIT-001` directly protects regulatory audit integrity across multi-domain deployments.
* **How would I explain it to a client?** *"Whenever we discover an edge case—like a missing hyphen in a policy number or a rule-version tag on a government review—we lock it into an automated regression test so it stays fixed forever."*

## 4. Simple Explanation (Level 1 — Non-Technical)

Sprint 3 is **future-proofing and safety-testing the office**. We installed a universal wall socket so we can plug in an AI assistant (Gemini) whenever we want—and if the AI is unplugged, the office keeps running smoothly on its deterministic rulebook at `$0` cost. We also fixed two real-world glitches (making sure government review logs carry the right rulebook stamp, and recognizing policy numbers without dashes) and verified everything with 10 automated checks.

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 3 applies three enterprise architecture patterns: **Dependency Inversion** (`BaseAIAdapter` isolating the domain from LLM SDKs), **Graceful Degradation** (`analyze_with_fallback` ensuring deterministic continuity), and **Contract-Driven Schema Enforcement** (`models.py` using `Literal` types and `Field` bounds across all API surfaces). Combined with `PRAGMA foreign_keys = ON` and ASGI `lifespan` initialization, the system transitions from a working prototype to a hardened, testable platform spine ready for Sprint 4 OCR and Sprint 5 RAG.

## 6. Developer Explanation (Level 3 — Engineering)

`POST /api/v1/documents/analyze` in `main.py` runs `classify_document()` and `extract_fields()`, then delegates to `analyze_with_fallback()` in `ai_adapter.py`. `get_ai_adapter("auto")` inspects `GEMINI_API_KEY`; when unset, `UnavailableAIAdapter.analyze()` returns `None`, causing `analyze_with_fallback()` to wrap deterministic outputs into `AIExtractionResponse`. When set, `GeminiAIAdapter` lazy-imports `google.genai`, invokes `client.interactions.create` with `AIExtractionOutput.model_json_schema()`, and validates the JSON payload. `backend/tests/test_api.py` exercises 10 end-to-end assertions via FastAPI `TestClient` against a freshly initialized SQLite database.

## 7. Main Architecture (Sprint 3 Hardened AI-Ready Spine)

```mermaid
flowchart LR
    Client["Client / pytest TestClient"] -->|"POST /api/v1/documents/analyze"| Main["FastAPI (main.py)<br/>ASGI lifespan -> init_db()"]
    Main --> Det["Sprint 2 Deterministic Core<br/>classify_document() + extract_fields()"]
    Det --> Fallback["analyze_with_fallback()<br/>(ai_adapter.py)"]
    Fallback --> Factory{"get_ai_adapter('auto')<br/>GEMINI_API_KEY set?"}
    Factory -->|"No ($0.00 Lock)"| Unavail["UnavailableAIAdapter<br/>returns None"]
    Factory -->|"Yes (Optional)"| Gemini["GeminiAIAdapter<br/>google.genai + JSON Schema"]
    Unavail --> RespDet["AIExtractionResponse<br/>deterministic_rule_baseline_fallback"]
    Gemini --> RespAI["AIExtractionResponse<br/>gemini_interactions_api"]
```

## 8. Data Flow & Swimlane (`POST /api/v1/documents/analyze` & Fallback Path)

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller / TestClient
    participant M as main.py (/analyze)
    participant D as Deterministic Services
    participant A as ai_adapter.py
    participant G as Gemini API (Optional)

    C->>M: POST /api/v1/documents/analyze (DocumentInput)
    M->>D: classify_document() + extract_fields()
    D-->>M: deterministic category, subtype, fields
    M->>A: analyze_with_fallback(..., provider="auto")
    A->>A: get_ai_adapter("auto") checks GEMINI_API_KEY
    alt GEMINI_API_KEY Missing ($0.00 Mode)
        A->>A: UnavailableAIAdapter -> None
        A-->>M: AIExtractionResponse (model_version="none_deterministic_fallback")
    else GEMINI_API_KEY Present
        A->>G: client.interactions.create(schema=AIExtractionOutput)
        G-->>A: Structured JSON output_text
        A->>A: AIExtractionOutput.model_validate_json()
        A-->>M: AIExtractionResponse (result_source="gemini_interactions_api")
    end
    M-->>C: 200 OK (AIExtractionResponse)
```

## 9. Code Structure (Verified Sprint 3 Files)

```text
backend/
├── app/
│   ├── main.py                      # Verified: ASGI lifespan, /api/v1/documents/analyze
│   ├── database.py                  # Verified: PRAGMA foreign_keys, 4 tables, prune_old_records, clear_all_tables
│   ├── models.py                    # Verified: Strict Pydantic v2 Literal & Field-bounded schemas
│   └── services/
│       ├── ai_adapter.py            # Verified: BaseAIAdapter, GeminiAIAdapter, UnavailableAIAdapter, fallback
│       ├── review.py                # Verified: AUDIT-001 rule_version lookup
│       └── extraction.py            # Verified: EXTRACT-001 Insurance pattern variants
└── tests/
    └── test_api.py                  # Verified: 10/10 automated end-to-end API tests
```

## 10. Important Files & Functions (Directly Verified)

| File | Symbol | Verified Role |
| :--- | :--- | :--- |
| `ai_adapter.py` | `BaseAIAdapter`, `UnavailableAIAdapter`, `GeminiAIAdapter` | Strategy/Adapter + Null-Object hierarchy for optional LLM execution. |
| `ai_adapter.py` | `analyze_with_gemini(text, domain)` | Checks `GEMINI_API_KEY`, lazy-imports `google.genai`, enforces `AIExtractionOutput` JSON schema. |
| `ai_adapter.py` | `analyze_with_fallback(...)` | Runs adapter and falls back cleanly to deterministic fields with `none_deterministic_fallback`. |
| `database.py` | `get_connection()`, `init_db()` | Enables `PRAGMA foreign_keys = ON;`, creates `documents`, `reviews`, `audit_events`, `telemetry_events`. |
| `database.py` | `prune_old_records()`, `clear_all_tables()` | FK-safe pruning for public demo bounds and deterministic test resets. |
| `models.py` | `DocumentInput`, `ReviewDecisionRequest`, `DomainType` | Strict `Literal["insurance", "govtech"]` and `Field(min_length=..., max_length=...)` bounds. |
| `test_api.py` | 10 `test_*` functions | Verifies health, categories, valid/invalid claims, `409` duplicate ID, `409` review lock, GovTech Marathi, AI fallback, `AUDIT-001`, `EXTRACT-001`. |

## 11. Libraries & Their Significance

* **`pydantic==2.10.4` (`Literal`, `Field`, `model_json_schema`, `model_validate_json`):** Enforces both API input bounds and structured LLM JSON output contracts.
* **`google.genai` (Optional, not pinned in `requirements.txt`):** Lazy-imported only if `GEMINI_API_KEY` is configured—keeping local/CI installs lightweight and `$0.00`.
* **`pytest==8.3.4` + `httpx==0.28.1` (`TestClient`):** Executes all 10 Sprint 1–3 tests in memory in sub-second time.

## 12. Implementation Sequence

1. Refactor FastAPI startup in `main.py` to `@asynccontextmanager async def lifespan(app)` calling `init_db()`.
2. Harden `database.py` with `PRAGMA foreign_keys = ON;`, explicit `FOREIGN KEY (document_id)` on `reviews`, and FK-safe cleanup helpers.
3. Build `ai_adapter.py` with `BaseAIAdapter`, `UnavailableAIAdapter`, `GeminiAIAdapter`, and `analyze_with_fallback()`.
4. Wire `POST /api/v1/documents/analyze` in `main.py`.
5. Resolve `AUDIT-001` in `review.py` and `EXTRACT-001` in `extraction.py`.
6. Lock all 10 behaviors in `backend/tests/test_api.py` (committed at `de4bb76`).

## 13. Integration Points

* **Upstream:** `POST /api/v1/documents/analyze` accepts `DocumentInput` from Swagger UI, `api-demo.html`, or `test_api.py`.
* **Internal:** Combines Sprint 2's `classify_document()` and `extract_fields()` with Sprint 3's `analyze_with_fallback()`.
* **External (Optional):** Connects to Google Gemini Interactions API only when `GEMINI_API_KEY` is present in environment variables.

## 14. Challenges & Root Causes (Verified in Code)

* **Windows SQLite File-Lock Races in Tests:** Deleting `doc_intel_local.db` via `os.remove(DB_PATH)` in `test_api.py` can hit `PermissionError` on Windows if a file handle lingers (handled with `try/except PermissionError`, and later solved cleanly via `clear_all_tables()` in `database.py`).
* **Missing Runtime Exception Catch in `GeminiAIAdapter` (Code Audit Finding):** While `analyze_with_gemini()` safely returns `None` when `GEMINI_API_KEY` is absent, the `genai.Client` call itself is **not** wrapped in a `try/except`. If a key *is* set and Gemini times out, returns a `429` quota error, or `google-genai` isn't installed, `/analyze` will raise an unhandled `500` instead of falling back gracefully.
* **Non-Standard Default Model Name (Code Audit Finding):** `ai_adapter.py` line 55 defaults `GEMINI_MODEL` to `"gemini-4-hydrogen"`, which should be verified against active Google AI Studio model IDs before enabling live API calls.

## 15. Design Decisions & Alternatives

* **Decision 1 — Adapter Pattern + Lazy Import over Direct SDK Calls:** Chosen so the repo runs with zero external AI packages installed and `$0.00` spend in CI and Hugging Face Spaces.
* **Decision 2 — Deterministic Fallback over Hard Failure (`503`):** Chosen because regulated operations desks prefer degraded, clearly labeled deterministic triage over complete downtime.
* **Decision 3 — Strict `Literal` Types in `models.py`:** Chosen to reject invalid domains or review statuses at the Pydantic boundary (`422`) before business logic executes.

## 16. Testing & Actual Results

* **Directly Verified in `backend/tests/test_api.py` (10 Tests):**
  1. `test_health` (`200`, `status == "ok"`)
  2. `test_categories_loaded` (`5` Insurance categories)
  3. `test_process_valid_claim_extracts_and_clears` (`passed=True`, `review_id=None`)
  4. `test_process_claim_missing_date_routes_to_review` (`passed=False`, `review_required=True`)
  5. `test_duplicate_document_id_rejected` (`200` then `409`)
  6. `test_review_decision_and_duplicate_decision_guard` (`200`, then `409`, `2` audit events)
  7. `test_govtech_marathi_ferfar_extraction` (`सातारा`, `FER-908`, `review_required=True`)
  8. `test_analyze_ai_ready_fallback` (`deterministic_rule_baseline_fallback`)
  9. `test_audit_001_govtech_review_decision_preserves_rule_version` (`rule_version != "ins-v1.0.0"`)
  10. `test_extract_001_insurance_pattern_variants` (`POL12345`, `Jaya Deshmukh`, `Comprehensive Motor`, `25-12-2026`)
* **Reported Results (`PROJECT_STATUS.md`):** `10/10` pytest passing at commit `de4bb76` (now part of `55/55` pytest + `15/15` CI gates).

## 17. Security & Governance Controls

* **Verified Controls:**
  * `$0.00` Zero-Egress Default (no outbound LLM calls unless `GEMINI_API_KEY` is explicitly injected).
  * `PRAGMA foreign_keys = ON;` preventing orphan review records.
  * `AUDIT-001` ensuring GovTech review decisions preserve exact `gov-mh-v1.0.0` provenance.
  * Strict Pydantic `min_length`/`max_length` bounds on `document_id`, `reason`, and `reviewer_id`.
* **Open Production Gaps:** No `try/except` resilience wrapper around live Gemini calls; no outbound PII redaction inside `analyze_with_gemini()` before sending `text` to an external LLM (addressed in Sprint 5's RAG PII guard and Sprint 7's multi-agent PII isolation).

## 18. Known Limitations

* **Live LLM Error Handling Gap:** `analyze_with_gemini()` lacks a `try/except` fallback for network timeouts, `ImportError`, or API `429`/`500` errors when `GEMINI_API_KEY` is set.
* **No PII Scrubbing on Raw `/analyze` External Call:** If `GEMINI_API_KEY` were enabled on `/api/v1/documents/analyze`, raw `text` would be sent to Gemini without PII redaction (`PRIV-01` risk—never use with real PII).
* **Local SQLite Persistence (`DATA-01`):** Still single-file SQLite; `prune_old_records()` is designed for public demo bounds, not regulated retention.

## 19. Business Value

* **Zero-Cost Portability:** Enables full stakeholder demos, CI regression gates, and air-gapped testing with `$0.00` LLM spend.
* **Vendor Independence:** Protects the enterprise from LLM lock-in by isolating model calls behind `BaseAIAdapter`.
* **Audit-Grade Regression Discipline:** Named defect tests (`AUDIT-001`, `EXTRACT-001`) prove to IT and audit teams that governance bugs are permanently locked out.

## 20. Client Explanation (Executive & Operations)

*"In Sprint 3, we made the platform AI-ready without making it AI-dependent. We built a clean adapter layer that can plug into Gemini using strict JSON contracts—or fall back automatically to our deterministic rules at zero cost whenever cloud AI is disabled. We also locked down foreign-key database integrity, fixed rule-version audit provenance across government reviews, and verified the entire foundation with 10 automated regression tests."*

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **Why use the Adapter + Null-Object pattern (`BaseAIAdapter` / `UnavailableAIAdapter`) instead of calling the Gemini SDK directly in `main.py`?** *(Tests clean architecture, vendor decoupling, and `$0.00` CI testability.)*
2. **During a code review of `ai_adapter.py`, what happens if `GEMINI_API_KEY` is set in production and the Gemini API times out?** *(Tests real code-reading depth—spotting the missing `try/except` fallback wrapper.)*
3. **Why does `database.py` run `PRAGMA foreign_keys = ON;` inside `get_connection()` on every single connection instead of just once in `init_db()`?** *(Tests SQLite internals—foreign key enforcement is per-connection in SQLite, not persisted in the DB file.)*

## 22. Lessons Learned

* **Fallback Logic Must Cover Runtime Failures, Not Just Missing Keys:** Checking `if not api_key:` handles offline mode, but production resilience also requires catching timeouts, rate limits, and malformed JSON exceptions.
* **Inspecting Actual Test Suites Reveals True Coverage:** Reading `test_api.py` confirmed all 10 baseline assertions, including the exact `AUDIT-001` and `EXTRACT-001` fixes.

## 23. Evidence References

* **Verified Directly:** `backend/app/services/ai_adapter.py`, `backend/app/database.py`, `backend/app/models.py`, `backend/tests/test_api.py`, `backend/app/services/review.py`, `backend/app/services/extraction.py`, `backend/app/main.py`, `README.md`, `PROJECT_STATUS.md`.
* **Reported:** Commit `de4bb76` (`10/10` pytest passing); full repo currently reported at `55/55` pytest and `15/15` CI gates.