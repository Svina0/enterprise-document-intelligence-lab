# Sprint 2: Governed Deterministic Pipeline, Human-in-the-Loop Review & Audit Trail

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified directly against uploaded `backend/app/services/classification.py`, `extraction.py`, `validation.py`, `review.py`, `audit.py`, `backend/app/main.py`, `README.md`, and `PROJECT_STATUS.md`. Taxonomy JSON bodies (`insurance_taxonomy_v1.json`, `govtech_taxonomy_v1.json`) and `test_api.py` are referenced via verified imports/reports.

---

## 1. Sprint Objective

Build the complete **deterministic, zero-LLM document processing pipeline** on top of Sprint 1's FastAPI + SQLite foundation:
1. Classify documents against versioned dual-domain taxonomies (`ins-v1.0.0`, `gov-mh-v1.0.0`).
2. Extract structured fields using OCR-resilient, bilingual (English + Marathi Devanagari) regular expressions.
3. Validate extracted fields against required-field rules, ambiguity flags, and mandatory GovTech safety policies.
4. Route exceptions and all GovTech land records into a **Human-in-the-Loop (HITL) Review Queue** with single-finalization protection (`HTTP 409`).
5. Record an **append-only audit trail** preserving `rule_version`, actor attribution, and original vs. corrected values.

---

## 2. Business Problem

In regulated Insurance FNOL and Maharashtra GovTech (7/12 & Ferfar) operations, "black-box automation" is rejected by auditors and operations heads for four reasons:
* **Unexplained Classification:** If a document matches multiple categories (e.g., a claim form with medical terms), silent auto-routing sends it to the wrong desk.
* **Missing Mandatory Fields:** Processing a claim without a `policy_number` or a Ferfar without a `survey_number` causes rework downstream.
* **Unauthorized Auto-Modification:** In Maharashtra land administration, AI must **never** auto-modify official 7/12 extracts—human officer sign-off is legally mandatory.
* **Broken Audit Provenance:** When a human reviewer overrides an extracted value, regulators need to see *what the system extracted*, *what the human changed*, *why*, and *which `rule_version` was active*.

Sprint 2 solves all four problems deterministically before any LLM or RAG model is added.

---

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 Deterministic Rule-Based Classification (`classification.py`)
* **What is it?** Keyword-driven document categorization backed by externalized, versioned JSON taxonomy configs (`insurance_taxonomy_v1.json`, `govtech_taxonomy_v1.json`).
* **Why is it needed?** Provides a fast, explainable, `$0.00` baseline that works offline and always exposes *which exact keywords* triggered a category.
* **How does it work?** `classify_document()` loads the domain taxonomy via `load_taxonomy(domain)`, lowercases input text, scores each category by matched keyword count, sorts descending, flags `ambiguous = len(matches) > 1`, and falls back to `"Other / Unclassified"` if zero keywords match.
* **Where is it used in our project?** `backend/app/services/classification.py`, called by `_process_document()`, `/api/v1/documents/classify`, `/api/v1/documents/extract`, and `/api/v1/documents/analyze` in `main.py`.
* **Which library implements it?** Python standard library (`json`, `pathlib`) + Pydantic `ClassificationResult`.
* **What alternatives exist?** Zero-shot LLM classification, fine-tuned BERT/IndicBERT classifiers, TF-IDF + Logistic Regression.
* **What are the trade-offs?** 100% deterministic, zero-cost, and instantly auditable; however, brittle against synonyms, typos, or paraphrased text that omits configured keywords.
* **How is it tested?** Verified via `POST /api/v1/documents/classify` and `/process` with single-match, multi-match (ambiguity), unclassified, and invalid-domain (`400`) payloads (reported in `PROJECT_STATUS.md`).
* **What are the security implications?** Rejects unknown domains (`ValueError` → `HTTP 400`), preventing path traversal into arbitrary JSON files because `DOMAIN_CONFIGS` uses a strict allowlist dictionary.
* **How would I explain it to a client?** *"Our baseline classifier works like a transparent rulebook—it tells you exactly which words matched and flags the document for a human whenever two categories overlap."*

### 3.2 Bilingual Regex Extraction & Unicode Normalization (`extraction.py`)
* **What is it?** Pattern-based structured field extraction paired with Devanagari numeral and punctuation normalization.
* **Why is it needed?** Extracts high-precision identifiers (`CLM-`, `POL-`, `FER-`, dates, amounts, Marathi district/taluka/village/survey fields) deterministically with zero hallucination risk.
* **How does it work?** `_normalize_ocr_text()` translates Marathi Devanagari digits (`०१२३४५६७८९` → `0123456789`) via `str.maketrans` and normalizes OCR visarga punctuation (`ः` → `:`). Domain-specific compiled regexes (`CLAIM_RE`, `AMOUNT_RE`, `DISTRICT_RE`, `SURVEY_RE`, `MUTATION_RE`) extract values using stop-boundary lookaheads (`GOV_STOP`) that preserve decimals (e.g., `1.45`) and tolerate OCR table pipes (`|`). Includes `MUTATION_ID_FALLBACK_RE` if OCR corrupts a Marathi label.
* **Where is it used in our project?** `backend/app/services/extraction.py` (`extract_fields()`), called in `_process_document()`, `/api/v1/documents/extract`, and `/api/v1/documents/analyze`.
* **Which library implements it?** Python standard library `re` + `str.maketrans` + Pydantic `ExtractionResult`.
* **What alternatives exist?** LLM structured JSON extraction, LayoutLMv3, spaCy NER, Azure Document Intelligence / Google Document AI.
* **What are the trade-offs?** Sub-millisecond speed, zero API cost, and zero fabrication; trade-off is maintenance overhead when completely new document layouts appear.
* **How is it tested?** Tested across Insurance FNOL and Marathi Ferfar texts (including OCR pipe artifacts and Devanagari numerals; Sprint 4 benchmarks reported `100%` local extraction).
* **What are the security implications?** Regexes must avoid catastrophic backtracking (ReDoS); `_clean_value()` strips boundary noise (`| : ; - _`) before persistence.
* **How would I explain it to a client?** *"Instead of guessing values with a generative model, we extract policy numbers, amounts, and Marathi land survey numbers using strict, auditable patterns that never invent data."*

### 3.3 Deterministic Rule Validation & Policy Gates (`validation.py`)
* **What is it?** A policy engine that checks extracted fields against taxonomy `required_fields`, classification ambiguity, and domain-level governance rules.
* **Why is it needed?** Separates *data extraction* from *business decisioning*, ensuring incomplete or high-risk documents never slip through silently.
* **How does it work?** `validate_document()` loads `cat_cfg` from the taxonomy, emits `ValidationIssue` (`UNCLASSIFIED` or `MISSING_REQUIRED_FIELD`), appends human-readable `review_reasons`, and computes:
  `passed = len(issues) == 0`
  `review_required = (not passed) or ambiguous or (domain == "govtech")`
* **Where is it used in our project?** `backend/app/services/validation.py`, called inside `_process_document()` in `main.py`.
* **Which library implements it?** Pure Python + Pydantic `ValidationIssue` and `ValidationResult`.
* **What alternatives exist?** Open Policy Agent (OPA/Rego), Drools, LLM-as-a-Judge.
* **What are the trade-offs?** Transparent, zero-dependency, and version-coupled to taxonomy JSON; as rules grow complex (cross-field math, regional legal rules), a dedicated policy engine like OPA may be warranted.
* **How is it tested?** Asserting `passed=False` and `review_required=True` when required fields are missing, when `ambiguous=True`, or whenever `domain == "govtech"`.
* **What are the security implications?** Enforces a **fail-closed governance gate** for GovTech—even when `passed=True` (all 8 Marathi fields extracted), `review_required` is forced to `True` so land records are never auto-modified.
* **How would I explain it to a client?** *"Every document must pass a strict checklist. If a required field is missing, if the category is ambiguous, or if it is a government land record, the system automatically pauses and routes it to an authorized human."*

### 3.4 Human-in-the-Loop (HITL) Review Queue & Single-Finalization Guard (`review.py`)
* **What is it?** A persistent SQLite review workflow (`REV-XXXXXXXX`) where human analysts inspect flagged documents, submit `Approved` or `Rejected` decisions, and propose field corrections.
* **Why is it needed?** Keeps humans accountable for exceptions and regulated decisions while preserving both the original machine extraction and human overrides.
* **How does it work?** `create_review_item()` inserts a `"Pending Review"` row storing `reasons_json` and `original_values_json`. `submit_decision()` checks if the review exists (`KeyError` → `HTTP 404`) and if `row["status"] in FINAL_DECISIONS` (`{"Approved", "Rejected"}` → `ValueError` → `HTTP 409 Conflict`), looks up the document's `rule_version`, updates `corrected_values_json` and `decided_at`, and logs a `REVIEW_DECISION` audit event.
* **Where is it used in our project?** `backend/app/services/review.py`, wired to `GET /api/v1/reviews`, `GET /api/v1/reviews/{review_id}`, and `POST /api/v1/reviews/{review_id}/decision` in `main.py`.
* **Which library implements it?** Python `sqlite3`, `uuid`, `datetime`, `json`, and FastAPI `HTTPException`.
* **What alternatives exist?** External BPM/workflow engines (Camunda, Temporal, ServiceNow, Salesforce Case Management).
* **What are the trade-offs?** Lightweight and self-contained for PoV; lacks SLA escalation timers, role-based queue assignment, and authenticated reviewer identity (`actor` is explicitly tagged `"{reviewer_id} (non_authenticated_demo)"`).
* **How is it tested?** Submitting a review decision (`200 OK`), verifying audit log creation, and re-submitting a second decision on the same `review_id` to confirm `409 Conflict`.
* **What are the security implications?** Single-finalization guard prevents post-approval tampering; however, `reviewer_id` is currently self-asserted in the JSON body until `AUTH-01` (OIDC/RBAC) is implemented.
* **How would I explain it to a client?** *"When a case needs human judgment, it enters a tracked review queue. An officer can approve, reject, or correct fields once—after that, the decision is locked against accidental overwrites."*

### 3.5 Append-Only Audit Trail & Rule-Version Provenance (`audit.py`)
* **What is it?** A chronological ledger (`audit_events` table, IDs `AUD-XXXXXXXXXX`) recording every pipeline execution and human decision with UTC timestamps, actor, payload JSON, `rule_version`, and `model_version`.
* **Why is it needed?** Regulated Insurance and GovTech audits require proving *who* did *what*, *when*, and *under which rule/model version*.
* **How does it work?** `record_audit_event()` generates a UUID-backed `AUD-` ID and inserts an immutable-intent row with `ensure_ascii=False` (preserving Marathi UTF-8). `get_audit_history(document_id)` returns events ordered `ORDER BY created_at ASC`.
* **Where is it used in our project?** `backend/app/services/audit.py`, called by `_process_document()`, `submit_decision()`, and later Sprint 5–7 RAG/Agent endpoints; exposed at `GET /api/v1/audit/{document_id}`.
* **Which library implements it?** Python `sqlite3`, `uuid`, `datetime`, `json`.
* **What alternatives exist?** AWS QLDB, PostgreSQL + WORM object storage (S3 Object Lock), immutable SIEM/Splunk streams.
* **What are the trade-offs?** Simple chronological traceability in local SQLite; **not** cryptographically tamper-evident (a local admin with file access could edit SQLite—logged under `DATA-01`).
* **How is it tested?** Processing a document, submitting a review decision, calling `GET /api/v1/audit/{document_id}`, and verifying both `DOCUMENT_PROCESSED` and `REVIEW_DECISION` appear in chronological order with matching `rule_version`.
* **What are the security implications?** Preserves original vs. corrected values for non-repudiation; requires `DATA-01` (WORM storage) and `AUTH-01` (verified actor identity) before production compliance.
* **How would I explain it to a client?** *"Every automated step and every human override writes a timestamped entry to the audit ledger, recording the exact rule version used so regulators can replay any decision."*

---

## 4. Simple Explanation (Level 1 — Non-Technical)

If Sprint 1 built the reception desk, **Sprint 2 builds the trained back-office workflow**. When a document arrives, the system:
1. **Sorts it** into the right folder using an official keyword checklist (**Classification**).
2. **Copies key details** like policy numbers, amounts, or Marathi survey numbers onto a clean form (**Extraction**).
3. **Checks for missing info or red flags**—and automatically stops all government land records for a human officer (**Validation**).
4. **Sends flagged cases to a human inbox** where an analyst can approve, reject, or correct them once (**Review Queue**).
5. **Writes every action into a permanent logbook** (**Audit Trail**).

---

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 2 implements a **clean, decoupled 5-stage deterministic pipeline** (`Classify → Extract → Validate → Review Gate → Audit`). By anchoring `classification.py` and `validation.py` to the same externalized taxonomy (`load_taxonomy(domain)`), rule governance stays centralized under a single `rule_version` (`ins-v1.0.0` / `gov-mh-v1.0.0`). Crucially, `review.py` resolves `rule_version` from the parent `documents` table if not passed explicitly, ensuring that human overrides remain linked to the exact rule baseline that triggered them—a foundational prerequisite for Sprint 8's Rule Drift monitoring.

---

## 6. Developer Explanation (Level 3 — Engineering)

`_process_document()` in `backend/app/main.py` orchestrates five pure/service calls sequentially:
1. `classify_document(doc.document_id, doc.text, doc.domain)` → returns `ClassificationResult` with `ambiguous` flag and `rule_version`.
2. `extract_fields(...)` → runs `_normalize_ocr_text()` (Devanagari digit translation + visarga fix) and domain-specific compiled regexes with `GOV_STOP` lookaheads, returning `ExtractionResult`.
3. `validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, doc.domain)` → evaluates `required_fields`, `ambiguous`, and `domain == "govtech"`, returning `ValidationResult`.
4. If `val.review_required` is `True`, `create_review_item()` inserts a `"Pending Review"` record in `reviews`.
5. `record_audit_event()` writes `DOCUMENT_PROCESSED` to `audit_events` with `ensure_ascii=False`. Later, `POST /api/v1/reviews/{review_id}/decision` calls `submit_decision()`, enforcing `FINAL_DECISIONS = {"Approved", "Rejected"}` (`409` on repeat) and writing a `REVIEW_DECISION` audit event.

---

## 7. Main Architecture (Sprint 2 Governed Pipeline)

```mermaid
flowchart LR
    Intake["POST /api/v1/documents/process<br/>(Sprint 1 Intake + 409 Guard)"] --> Cls["1. Classification<br/>classification.py<br/>(Taxonomy Keywords + Ambiguity)"]
    Tax[("Versioned Taxonomies<br/>ins-v1.0.0 / gov-mh-v1.0.0")] -.-> Cls
    Tax -.-> Val
    Cls --> Ext["2. Extraction<br/>extraction.py<br/>(Devanagari Norm + Regex)"]
    Ext --> Val{"3. Validation Gate<br/>validation.py<br/>(Required Fields / Ambiguous / GovTech)"}
    Val -->|"review_required = False"| Persist["SQLite: documents"]
    Val -->|"review_required = True"| RevQ["4. Human Review Queue<br/>review.py (REV-*)<br/>Pending Review"]
    Persist --> Aud["5. Audit Trail<br/>audit.py (AUD-*)<br/>DOCUMENT_PROCESSED"]
    RevQ --> Aud
    Human["Human Reviewer<br/>POST /reviews/{id}/decision"] -->|"Single Finalization (409 Guard)"| RevQ
    RevQ -->|"REVIEW_DECISION"| Aud
```

---

## 8. Data Flow & Swimlane (End-to-End Processing + Human Review)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client / Caller
    participant M as main.py (_process_document)
    participant S as Services (Classify / Extract / Validate)
    participant R as review.py (SQLite: reviews)
    participant A as audit.py (SQLite: audit_events)
    participant H as Human Reviewer

    C->>M: POST /api/v1/documents/process
    M->>S: classify_document() -> extract_fields() -> validate_document()
    S-->>M: cls, ext, val (review_required=True/False)
    M->>M: INSERT INTO documents (extracted_json, validation_json, rule_version)
    opt val.review_required == True
        M->>R: create_review_item(doc_id, reasons, original_values)
        R-->>M: review_id (REV-*)
    end
    M->>A: record_audit_event("DOCUMENT_PROCESSED", rule_version)
    A-->>M: audit_id (AUD-*)
    M-->>C: 200 OK (ProcessResponse + review_id + audit_event_id)

    Note over H,A: Asynchronous Human-in-the-Loop Decision
    H->>R: POST /api/v1/reviews/{review_id}/decision (Approved/Rejected + corrections)
    alt Already Finalized
        R-->>H: 409 Conflict
    else Pending Review
        R->>R: UPDATE reviews SET status, corrected_values_json, decided_at
        R->>A: record_audit_event("REVIEW_DECISION", original vs proposed_corrections)
        R-->>H: 200 OK (Updated Review + audit_event_id)
    end
```

---

## 9. Code Structure (Verified Sprint 2 Service Layer)

```text
backend/app/
├── main.py                        # Verified: Wires /classify, /extract, /process, /reviews/*, /audit/*
├── config/
│   ├── insurance_taxonomy_v1.json # Referenced: ins-v1.0.0 categories, keywords, required_fields
│   └── govtech_taxonomy_v1.json   # Referenced: gov-mh-v1.0.0 categories, keywords, required_fields
└── services/
    ├── classification.py          # Verified: load_taxonomy(), classify_document()
    ├── extraction.py              # Verified: _normalize_ocr_text(), extract_fields()
    ├── validation.py              # Verified: validate_document()
    ├── review.py                  # Verified: create_review_item(), list/get_review(), submit_decision()
    └── audit.py                   # Verified: record_audit_event(), get_audit_history()
```

---

## 10. Important Files & Functions (Verified Code References)

| File | Function / Constant | Verified Behavior |
|---|---|---|
| `classification.py` | `load_taxonomy(domain)` | Allowlist lookup in `DOMAIN_CONFIGS`; raises `ValueError` on unknown domain. |
| `classification.py` | `classify_document(...)` | Counts keyword hits, sorts descending, flags `ambiguous = len(matches) > 1`, defaults to `"Other / Unclassified"`. |
| `extraction.py` | `_normalize_ocr_text(text)` | Converts Devanagari digits (`०–९` → `0–9`) and fixes OCR visarga (`ः` → `:`). |
| `extraction.py` | `extract_fields(...)` | Runs domain-specific compiled regexes (`GOV_STOP`, `MUTATION_ID_FALLBACK_RE`, `AMOUNT_RE`, `CLAIM_RE`, etc.) and maps dates by `document_type`. |
| `validation.py` | `validate_document(...)` | Checks `UNCLASSIFIED`, `MISSING_REQUIRED_FIELD`, `ambiguous`, and forces `review_required=True` for all `govtech` documents. |
| `review.py` | `submit_decision(...)` | Enforces `FINAL_DECISIONS = {"Approved", "Rejected"}` (`ValueError` → `409`), resolves `rule_version` from `documents`, updates `reviews`, logs `REVIEW_DECISION`. |
| `audit.py` | `record_audit_event(...)` | Inserts `AUD-*` row with UTC ISO timestamp, `ensure_ascii=False`, `rule_version`, and optional `model_version`. |
| `audit.py` | `get_audit_history(document_id)` | Returns chronological (`ORDER BY created_at ASC`) audit trail for a document. |

---

## 11. Libraries & Their Significance

Sprint 2 introduces **zero new external pip dependencies**—it runs entirely on Python 3.12 standard library modules (`re`, `json`, `uuid`, `datetime`, `pathlib`, `sqlite3`) plus Sprint 1's `pydantic` and `fastapi`. This keeps the deterministic core fast, air-gappable, and `$0.00` in runtime cost.

---

## 12. Implementation Sequence

1. Build `classification.py` to load versioned taxonomies and detect keyword matches + ambiguity.
2. Build `extraction.py` with Devanagari normalization and OCR-tolerant bilingual regexes.
3. Build `validation.py` to evaluate `required_fields`, ambiguity, and mandatory GovTech review policy.
4. Build `audit.py` for append-only `AUD-*` event logging and chronological retrieval.
5. Build `review.py` for `REV-*` queue creation, retrieval, single-finalization `submit_decision()`, and automatic `REVIEW_DECISION` auditing.
6. Wire all five services into `_process_document()` and expose `/reviews/*` and `/audit/{document_id}` in `main.py`.

---

## 13. Integration Points

* **Upstream:** Receives validated `DocumentInput` from Sprint 1 (`POST /api/v1/documents/process`) and OCR-extracted text from Sprint 4 (`POST /api/v1/documents/upload`).
* **Downstream:** Persists into SQLite tables (`documents`, `reviews`, `audit_events`) via `app.database.get_connection()`.
* **Cross-Sprint Reuse:** `classify_document()`, `extract_fields()`, `validate_document()`, and `record_audit_event()` are reused directly by Sprint 3 (AI fallback), Sprint 5 (Grounded RAG), Sprint 6 (Single Agent), and Sprint 7 (Multi-Agent).

---

## 14. Challenges & Root Causes

* **OCR Devanagari Numerals & Visarga Corruption:** Marathi OCR frequently outputs Devanagari numerals (`०–९`) or misreads colons (`:`) as visarga (`ः`), breaking standard regexes. *Mitigation:* `_normalize_ocr_text()` normalizes both before regex matching without mutating Marathi words.
* **Decimal Truncation in GovTech Land Areas:** Naive period-delimited stop patterns cut off `"1.45 Hectare"` at `"1"`. *Mitigation:* `GOV_STOP` uses a negative lookahead `\.(?!\d)` so periods followed by digits are preserved.
* **Missing `rule_version` on Review Decisions:** Reviewers submit decisions without knowing which taxonomy version processed the original document. *Mitigation:* `submit_decision()` queries `documents.rule_version` automatically so audit provenance is never lost.

---

## 15. Design Decisions & Alternatives

* **Decision 1 — Deterministic Baseline Before LLM:** Chosen so the system has a `$0.00`, explainable, offline-capable floor that never hallucinates IDs or land survey numbers.
* **Decision 2 — Mandatory Human Review for All GovTech Documents:** Hardcoded in `validation.py` (`domain == "govtech"` → `review_required = True`) rather than relying on confidence thresholds, honoring the legal reality that official 7/12 land records must never be auto-modified.
* **Decision 3 — Store Both `original_values` and `proposed_corrections`:** Preserves the exact delta between machine extraction and human judgment, enabling future accuracy evaluation and Rule Drift detection.

---

## 16. Testing & Actual Results

* **Verified in Code:** All 5 service modules and their FastAPI routes in `main.py` are directly inspected and verified.
* **Reported in `PROJECT_STATUS.md` & `README.md`:** Sprint 2 baseline pipeline verified via `test_api.py` (contributing to `10/10` at Sprint 3 and `55/55` pytest + `15/15` CI gates at Sprint 8).
* **Not Directly Inspected in This Turn:** Individual test assertions inside `backend/tests/test_api.py`.

---

## 17. Security & Governance Controls

* **Verified Controls:**
  * Strict domain allowlist (`DOMAIN_CONFIGS`) preventing arbitrary file reads.
  * Parameterized SQL (`?`) across `review.py` and `audit.py`.
  * Single-finalization guard (`FINAL_DECISIONS` → `HTTP 409`) preventing double-approval or post-hoc decision overwrites.
  * Explicit non-authenticated actor tagging: `actor=f"{reviewer_id} (non_authenticated_demo)"` so no auditor mistakes demo reviewer IDs for verified SSO identities.
  * Fail-closed GovTech human-review gate.
* **Open Production Blockers:** `AUTH-01` (verified OIDC reviewer identity & RBAC), `DATA-01` (immutable WORM audit storage instead of local SQLite).

---

## 18. Known Limitations

* **Keyword Brittleness:** `classification.py` relies on exact substring matches; paraphrased documents without configured keywords fall into `"Other / Unclassified"`.
* **Layout-Sensitive Regexes:** `extraction.py` handles structured key-value lines and OCR pipes well, but free-form narrative paragraphs require LLM/NER assistance (addressed in Sprints 3 & 5).
* **Unauthenticated Reviewer Identity:** `reviewer_id` is passed in the request body (`AUTH-01` blocker).
* **No Queue Aging / SLA Escalation Yet:** `reviews` stores `created_at`, but automated SLA alerts for unattended items remain a governance/LLMOps extension.

---

## 19. Business Value

* **Zero-Hallucination Core:** Delivers deterministic classification, bilingual extraction, and policy validation at `$0.00` token cost.
* **Audit-Ready Human Oversight:** Captures original values, human corrections, reasons, and `rule_version` in a single chronological trail—directly answering CISO and regulatory audit questions.
* **Safe GovTech Adoption:** Proves AI can assist Maharashtra revenue officers without ever crossing the legal red line of auto-modifying land records.

---

## 20. Client Explanation (Executive & Operations)

*"Sprint 2 is our governed decision engine. Before any generative AI touches a claim or a 7/12 land record, our deterministic pipeline classifies it against an approved rulebook, extracts key fields in English or Marathi, checks every mandatory requirement, and automatically routes exceptions—and 100% of government land records—to a human review queue. Every machine step and human override is logged with the exact rule version used."*

---

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **Why hardcode `review_required = True` for all GovTech documents even when `validation.passed == True`?** *(Tests domain-risk governance vs. blind automation.)*
2. **Why store both `original_values` and `proposed_corrections` in the `REVIEW_DECISION` audit event?** *(Tests audit provenance, non-repudiation, and feeding human overrides into Rule Drift analysis.)*
3. **Why tag `actor` as `"{reviewer_id} (non_authenticated_demo)"` in `review.py`?** *(Tests security honesty and preventing false audit assurance before `AUTH-01` is built.)*

---

## 22. Lessons Learned

* **Governance Is Code, Not Slides:** Encoding `domain == "govtech"` → mandatory review and `FINAL_DECISIONS` → `409` directly in Python guarantees policies cannot be bypassed by UI bugs.
* **Bilingual Engineering Details Matter:** Small details like `DEVANAGARI_DIGITS`, visarga normalization, and `ensure_ascii=False` separate working Indian-language systems from English-only demos.

---

## 23. Evidence References

* **Verified Directly:** `backend/app/services/classification.py`, `extraction.py`, `validation.py`, `review.py`, `audit.py`, `backend/app/main.py`, `README.md`, `PROJECT_STATUS.md`.
* **Reported:** `backend/tests/test_api.py`, `55/55` pytest passing, `15/15` CI gates.