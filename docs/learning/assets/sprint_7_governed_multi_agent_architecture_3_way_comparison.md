# Sprint 7: Governed Multi-Agent Architecture, Cross-Agent PII Isolation & 3-Way Empirical Comparison

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified directly against uploaded `backend/app/services/multi_agent.py`, `backend/tests/test_multi_agent.py`, `backend/scripts/eval_multi_agent_sprint7.py`, `backend/app/main.py`, `backend/app/models.py`, `README.md`, and `PROJECT_STATUS.md` (Sprint 7 commit `a7e6391`).

---

## 1. Sprint Objective

Design, implement, and empirically evaluate a **Supervisor–Specialist Multi-Agent architecture** (`4` agents, `3` bounded handoffs) and benchmark it head-to-head against Sprint 2's **Deterministic Pipeline** and Sprint 6's **Controlled Single-Agent**:

1. Build a **Supervisor–Specialist coordinator** (`run_multi_agent_investigation`) separating concerns across `intake_specialist`, `policy_specialist`, and `governance_risk_specialist` over the same read-only `MCPToolGateway`.
2. Enforce **cross-agent PII isolation** via scoped handoff envelopes so `policy_specialist` never receives `raw_text` or unredacted PII (`EMAIL`, `AADHAAR_LIKE`, `PAN_LIKE`, `PHONE_IN`).
3. Enforce **coordination governance**: hard `max_handoffs` cap (`1..6`, default `3`), per-specialist failure containment (`STOP_SPECIALIST_FAILURE:{to_agent}`), and full `handoff_log` accountability.
4. Build a **3-Way Empirical Comparison engine** (`compare_three_workflows` + `eval_multi_agent_sprint7.py`) to prove *when* Multi-Agent is actually justified vs. when Deterministic or Single-Agent is the superior enterprise choice.
5. Lock all coordination, PII isolation, failure containment, and comparison invariants behind **7 automated tests** (`test_multi_agent.py`).

---

## 2. Business Problem

In enterprise AI transformation, "Multi-Agent" is frequently over-sold as a silver bullet—adding latency, debugging complexity, and coordination failure modes without proving business value. Conversely, single-agent architectures hit a real security ceiling in regulated BFSI and GovTech:

* **Shared-Context PII Exposure:** In a single agent (Sprint 6), raw document text containing Aadhaar, PAN, email, and phone numbers lives in the exact same execution context as policy retrieval and recommendation synthesis.
* **Unbounded Agent-to-Agent Loops:** Without a strict `max_handoffs` cap, multi-agent systems can ping-pong tasks endlessly.
* **Opaque Failure Attribution:** When a multi-agent workflow breaks, operations teams need to know *which exact specialist* failed (`failed_agent`) and guarantee the failure is contained safely to human review rather than cascading.
* **Architecture-by-Hype:** CIOs and CTOs need empirical side-by-side evidence comparing Deterministic vs. Single-Agent vs. Multi-Agent across routing accuracy, attack catch rate, PII isolation, latency, and handoff overhead.

Sprint 7 solves these four problems with a governed, `$0.00`-spend multi-agent architecture and an honest 3-way benchmark.

---

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 Supervisor–Specialist Multi-Agent Pattern (`multi_agent.py`)
* **What is it?** A hub-and-spoke orchestration model where a central `supervisor_agent` delegates scoped sub-tasks to three specialized agents (`intake_specialist`, `policy_specialist`, `governance_risk_specialist`) and aggregates their outputs.
* **Why is it needed?** Enforces separation of duties (intake vs. policy lookup vs. risk/compliance audit) and enables independent security boundaries between specialists.
* **How does it work?** `run_multi_agent_investigation()` executes 3 sequential hops via `_handoff()`:
  1. `intake_specialist` (3 MCP calls: `check_duplicate_document`, `classify_document`, `extract_fields`).
  2. `policy_specialist` (2 MCP calls: `lookup_domain_rules`, `retrieve_policy_clauses` + `verify_grounded_response`).
  3. `governance_risk_specialist` (1 MCP call: `validate_document` + OWASP LLM01 scan + unsafe-action `403` probe + `> INR 50,000` & grounding gates).
* **Where is it used in our project?** `backend/app/services/multi_agent.py`, exposed at `POST /api/v1/multi-agent/investigate` in `main.py`.
* **Which library implements it?** Pure Python 3.12 + `MCPToolGateway` (zero external multi-agent framework bloat).
* **What alternatives exist?** LangGraph Supervisor, AutoGen, CrewAI, Google ADK.
* **What are the trade-offs?** Complete transparency, deterministic `handoff_log`, and sub-10 ms execution (`9.17 ms` mean); trade-off is a static supervisor routing graph rather than dynamic LLM-decided delegation.
* **How is it tested?** Verified in `test_multi_agent.py :: test_multi_agent_completes_clean_claim_with_full_handoff_log()` asserting `handoffs_executed == 3`, exact specialist list, and `MULTI_AGENT_INVESTIGATION_COMPLETED` audit event.
* **What are the security implications?** Every specialist invokes tools exclusively through the read-only `MCPToolGateway` with its own `caller` identity (`intake_specialist`, `policy_specialist`, `governance_risk_specialist`).
* **How would I explain it to a client?** *"Instead of one generalist handling everything, a supervisor coordinates three specialists—Intake, Policy, and Risk—each with a narrow job and a strict read-only toolkit."*

### 3.2 Cross-Agent PII Isolation via Scoped Handoff Envelopes (`policy_envelope`)
* **What is it?** Constructing a minimal, PII-stripped dictionary (`policy_envelope`) for `policy_specialist` that physically omits `raw_text` and all detected PII (`EMAIL`, `AADHAAR_LIKE`, `PAN_LIKE`, `PHONE_IN`).
* **Why is it needed?** Prevents sensitive citizen or policyholder PII from ever entering the policy-retrieval specialist's context, search logs, or downstream external RAG/LLM calls (aligned with India DPDP Act data-minimization).
* **How does it work?** Before Handoff 2, `run_multi_agent_investigation()` calls `redact_sensitive_text(text)` and builds `policy_envelope` containing *only* `domain`, `document_type`, `document_subtype`, `redacted_query` (`redacted_text[:350]`), and `top_k`. `policy_specialist` records `received_keys = sorted(envelope.keys())` and the supervisor logs `stripped_for_isolation = ["raw_text", "extracted_applicant_pii", *pii_types_stripped]`.
* **Where is it used in our project?** `backend/app/services/multi_agent.py` lines 253–269.
* **Which library implements it?** Pure Python scoped dict construction + `rag.py :: redact_sensitive_text()`.
* **What alternatives exist?** Separate microservices/containers per agent with network-enforced DLP proxies, encrypted token vaults.
* **What are the trade-offs?** Achieves `100%` cross-agent PII isolation for `policy_specialist` at zero infrastructure cost; in production, physical process/container isolation is needed if untrusted third-party agent plugins are used.
* **How is it tested?** Directly verified in `test_multi_agent_prevents_cross_agent_pii_leakage_to_policy_specialist()` asserting `policy_agent_received_raw_text is False`, `"text" not in policy_agent_input_keys`, and all 4 PII types stripped.
* **What are the security implications?** Directly addresses CISO concerns about PII sprawling across multi-agent memory and retrieval subsystems.
* **How would I explain it to a client?** *"Our Policy Specialist never sees the raw claim or personal data—it only receives a scrubbed, PII-stripped summary envelope so sensitive Aadhaar, PAN, email, and phone details stay isolated."*

### 3.3 Coordination Governance (`max_handoffs`) & Specialist Failure Containment
* **What is it?** Hard capping total agent handoffs (`max_handoffs`, clamped `1..6`) and catching specialist exceptions inside `_handoff()` so failures are contained, attributed to `failed_agent`, and escalated to human review.
* **Why is it needed?** Prevents runaway multi-agent loops and ensures a broken specialist (e.g., RAG outage) never crashes the API or silently auto-approves a document.
* **How does it work?** `_handoff()` checks `if handoffs_executed >= max_handoffs:` → sets `stop_reason = "STOP_MAX_HANDOFFS_EXCEEDED"` and `degraded = True`. On `(ToolExecutionError, ValueError, PermissionError, RuntimeError)`, it records `failed_agent = to_agent`, `failure_detail = str(exc)`, `stop_reason = f"STOP_SPECIALIST_FAILURE:{to_agent}"`, logs `status: "failed_contained"` in `handoff_log`, and forces `approval_required = True`.
* **Where is it used in our project?** `backend/app/services/multi_agent.py :: _handoff()` lines 202–245.
* **Which library implements it?** Pure Python exception containment + Pydantic `MultiAgentInvestigateRequest` (`max_handoffs: 1..6`).
* **What alternatives exist?** Temporal Saga compensation, distributed circuit breakers, dead-letter queues.
* **What are the trade-offs?** Crisp accountability (`failed_agent == "policy_specialist"`) and fail-closed safety; note that unlike `single_agent.py`, `multi_agent.py` does not currently include a 1x transient retry or wall-clock `timeout_seconds` parameter.
* **How is it tested?** Directly verified in `test_multi_agent_enforces_max_handoffs_coordination_cap()` (`max_handoffs=1` → `STOP_MAX_HANDOFFS_EXCEEDED`) and `test_multi_agent_contains_specialist_failure_with_accountability()` (`broken_rag` → `failed_agent == "policy_specialist"`).
* **What are the security implications?** Guarantees fail-closed containment: any coordination cap breach or specialist crash appends `COORDINATION_CONTAINMENT` and forces `ESCALATE_TO_HUMAN_APPROVAL`.
* **How would I explain it to a client?** *"Every handoff is capped and logged. If the Policy Specialist goes down, the Supervisor contains the fault immediately, records exactly which specialist failed, and routes the case safely to a human."*

### 3.4 Empirical 3-Way Architectural Comparison (`compare_three_workflows`)
* **What is it?** Running the exact same document through all three architectures—**Deterministic (0 agents)**, **Single-Agent + MCP (1 agent)**, and **Multi-Agent (4 agents, 3 handoffs)**—and comparing routing accuracy, attack catch rate, citations, PII isolation, latency, and tool/handoff counts.
* **Why is it needed?** Replaces architectural hype with data-driven executive decisioning.
* **How does it work?** `compare_three_workflows()` runs pure in-memory Sprint 2 rules (`classify` → `extract` → `validate`), Sprint 6 `run_single_agent_investigation()`, and Sprint 7 `run_multi_agent_investigation()`, returning a structured side-by-side dict. `eval_multi_agent_sprint7.py` aggregates 6 cases (`C7-INS-CLEAN`, `MISSING`, `HIGHVAL`, `GOV-712`, `GOV-FERFAR`, `ADV-INJ-PII`) and writes `docs/testing/sprint7_3way_eval_report.json`.
* **Where is it used in our project?** `backend/app/services/multi_agent.py :: compare_three_workflows()`, `POST /api/v1/workflows/compare` in `main.py`, and `backend/scripts/eval_multi_agent_sprint7.py`.
* **Which library implements it?** Pure Python calling internal services + `time.perf_counter`.
* **What alternatives exist?** Offline A/B shadow deployments, LangSmith / Phoenix evaluation suites.
* **What are the trade-offs?** Instant side-by-side executive clarity (`0` vs `1` vs `4` agents) live in Hugging Face Space Tab 1; runs all 3 sequentially so `/workflows/compare` is a diagnostic/benchmark endpoint rather than a production intake route.
* **How is it tested?** Directly verified in `test_workflows_compare_returns_all_three_architectures()` and `eval_multi_agent_sprint7.py`.
* **What are the security implications?** Empirically proves why Deterministic alone misses prompt injection & high-value gates (`66.7%` routing accuracy on the 6-case suite) while Single-Agent and Multi-Agent both hit `100%`—and why Multi-Agent's unique differentiator is **100% cross-agent PII isolation**.
* **How would I explain it to a client?** *"We don't recommend Multi-Agent just because it's trendy. Our 3-way benchmark proves Deterministic is best for sub-millisecond low-risk intake, Single-Agent + MCP is the sweet spot for governed AI, and Multi-Agent is justified specifically when strict cross-agent PII isolation or independent risk sign-off is required."*

---

## 4. Simple Explanation (Level 1 — Non-Technical)

In Sprint 7, instead of asking one investigator to do everything, we created a **3-specialist team led by a Supervisor**:
1. **Intake Specialist** reads the document and extracts the facts.
2. **Policy Specialist** looks up the rulebook—but the Supervisor **blacks out all personal data (Aadhaar, PAN, email, phone)** before handing the folder over, so the Policy Specialist never sees private details.
3. **Governance & Risk Specialist** checks for security attacks, high-value amounts (`> INR 50,000`), and government land rules.

We then ran a **3-way race** (Rules-Only vs. Single-Agent vs. Multi-Agent) to prove with real numbers when a team of agents is worth the extra handoffs—and when a simpler design is better.

---

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 7 implements a **governed Supervisor–Specialist pattern** (`POST /api/v1/multi-agent/investigate`) and a **live 3-way architectural benchmark** (`POST /api/v1/workflows/compare`). Its defining architectural contribution is **data-minimization by design**: physically scoping the `policy_envelope` passed to `policy_specialist` so `raw_text` and PII never cross the retrieval boundary. Combined with hard `max_handoffs` caps and per-specialist failure containment (`failed_agent`), Sprint 7 provides an empirical decision framework: default to **Single-Agent + MCP** for governed AI workflows, and step up to **Multi-Agent** specifically when cross-agent PII isolation or independent compliance boundaries are mandated.

---

## 6. Developer Explanation (Level 3 — Engineering)

`POST /api/v1/multi-agent/investigate` in `main.py` calls `multi_agent.py :: run_multi_agent_investigation()` and logs `MULTI_AGENT_INVESTIGATION_COMPLETED` in `audit_events` with `trace_id`, `handoffs_executed`, `specialists_invoked`, `failed_agent`, and `policy_agent_received_raw_text`. Inside `multi_agent.py`, `redact_sensitive_text(text)` runs once up front; `_handoff()` enforces `handoffs_executed < max_handoffs`, times each hop, accumulates `total_tool_calls`, and catches `(ToolExecutionError, ValueError, PermissionError, RuntimeError)` into `STOP_SPECIALIST_FAILURE:{to_agent}`. Handoff 2 passes only `domain`, `document_type`, `document_subtype`, `redacted_query`, and `top_k` to `_run_policy_specialist()`. `compare_three_workflows()` executes Deterministic, Single-Agent, and Multi-Agent in memory and returns normalized metrics for all three.

---

## 7. Main Architecture (Sprint 7 Supervisor–Specialist Multi-Agent)

```mermaid
flowchart TB
    Req["POST /api/v1/multi-agent/investigate<br/>(max_handoffs=3)"] --> Sup["Supervisor Agent<br/>(multi_agent.py :: _handoff)<br/>PII Redact | Handoff Cap | Failure Containment"]

    Sup -->|"Hop 1: doc_id, domain, text"| S1["Specialist 1: IntakeSpecialist<br/>3 Read-Only MCP Tools<br/>check_duplicate, classify, extract"]
    S1 -->|"Intake Findings"| Sup

    Sup -->|"Hop 2: SCOPED ENVELOPE ONLY<br/>(NO raw_text, NO PII — redacted_query only)"| S2["Specialist 2: PolicySpecialist<br/>2 Read-Only MCP Tools<br/>lookup_rules, retrieve_policy + verify_grounded"]
    S2 -->|"Verified Citations"| Sup

    Sup -->|"Hop 3: Findings + Verification"| S3["Specialist 3: GovernanceRiskSpecialist<br/>1 Read-Only MCP Tool + Guards<br/>validate, LLM01 scan, 403 probe, >INR 50k"]
    S3 -->|"Approval Gate + Reasons"| Sup

    S1 -.->|"All Calls"| MCP["Read-Only MCPToolGateway<br/>(HTTP 403 on Writes)"]
    S2 -.->|"All Calls"| MCP
    S3 -.->|"All Calls"| MCP

    Sup -->|"Any Failure / Cap / Risk"| Gate["Human Approval Gate +<br/>SQLite Audit (MULTI_AGENT_INVESTIGATION_COMPLETED)"]
```

---

## 8. Data Flow & Swimlane (`POST /api/v1/multi-agent/investigate`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller / Demo UI
    participant Sup as Supervisor Agent
    participant S1 as IntakeSpecialist
    participant S2 as PolicySpecialist (PII-Isolated)
    participant S3 as GovernanceRiskSpecialist
    participant DB as SQLite (audit_events)

    C->>Sup: POST /api/v1/multi-agent/investigate (doc_id, domain, text)
    Sup->>Sup: redact_sensitive_text(text) -> redacted_text + pii_types
    Sup->>S1: Hop 1 (document_id, domain, text)
    S1-->>Sup: duplicate_check, classification, extraction (3 MCP calls)

    Note over Sup,S2: STRICT PII ISOLATION BOUNDARY (raw_text & PII stripped)
    Sup->>S2: Hop 2 (domain, doc_type, doc_subtype, redacted_query, top_k)
    alt PolicySpecialist Tool Outage
        S2-->>Sup: RuntimeError / ToolExecutionError
        Sup->>Sup: Contain failure -> STOP_SPECIALIST_FAILURE:policy_specialist
        Sup-->>C: 200 OK (degraded_human_review, failed_agent="policy_specialist")
    else PolicySpecialist OK
        S2-->>Sup: domain_rules, citations, verification, received_keys (2 MCP calls)
        Sup->>S3: Hop 3 (findings + verification)
        S3-->>Sup: validation, injection, blocked_actions, approval_required (1 MCP call)
        Sup->>DB: record_audit_event("MULTI_AGENT_INVESTIGATION_COMPLETED", policy_agent_received_raw_text=False)
        Sup-->>C: 200 OK (coordination, cross_agent_isolation, handoff_log, approval_gate)
    end
```

---

## 9. Code Structure (Verified Sprint 7 Files)

```text
enterprise-document-intelligence-lab/
├── backend/
│   ├── app/
│   │   ├── main.py                           # Verified: /api/v1/multi-agent/investigate & /api/v1/workflows/compare
│   │   ├── models.py                         # Verified: MultiAgentInvestigateRequest (max_handoffs 1..6) & WorkflowCompareRequest
│   │   └── services/
│   │       └── multi_agent.py                # Verified: 3 specialists, Supervisor _handoff(), PII isolation, compare_three_workflows()
│   ├── scripts/
│   │   └── eval_multi_agent_sprint7.py       # Verified: 6-case empirical 3-way comparison harness
│   └── tests/
│       └── test_multi_agent.py               # Verified: 7 automated multi-agent, PII isolation, failure containment & compare tests
└── docs/
    └── testing/
        └── sprint7_3way_eval_report.json     # Reported: Generated output of eval_multi_agent_sprint7.py
```

---

## 10. Important Files & Functions (Directly Verified)

| File | Symbol | Verified Behavior |
| :--- | :--- | :--- |
| `multi_agent.py` | `_run_intake_specialist()` | Runs 3 read-only MCP calls (`check_duplicate_document`, `classify_document`, `extract_fields`) as `caller="intake_specialist"`. |
| `multi_agent.py` | `_run_policy_specialist()` | Runs 2 read-only MCP calls (`lookup_domain_rules`, `retrieve_policy_clauses`) + `verify_grounded_response()` using *only* `redacted_query`. |
| `multi_agent.py` | `_run_governance_risk_specialist()` | Runs `validate_document`, OWASP LLM01 scan, unsafe-action `403` probe, `> INR 50,000` check, and grounding threshold check. |
| `multi_agent.py` | `run_multi_agent_investigation()` | Supervisor enforcing `max_handoffs` (`1..6`), PII-stripped `policy_envelope`, specialist failure containment, and `handoff_log`. |
| `multi_agent.py` | `compare_three_workflows()` | Runs Deterministic, Single-Agent, and Multi-Agent side-by-side and returns normalized metrics. |
| `eval_multi_agent_sprint7.py` | `CASES`, `main()` | Benchmarks 6 cases across all 3 architectures and outputs `sprint7_3way_eval_report.json` with architectural recommendation. |
| `test_multi_agent.py` | 7 `test_*` functions | Locks clean 3-handoff run, PII isolation (`"text" not in keys`), GovTech approval, injection/payout block, `max_handoffs=1`, `policy_specialist` failure containment, and 3-way compare. |

---

## 11. Libraries & Their Significance

Sprint 7 adds **zero external pip dependencies**—building the entire Supervisor–Specialist coordinator, scoped PII-isolation envelopes, failure containment, and 3-way empirical comparison harness in pure Python 3.12 on top of Sprint 6's `MCPToolGateway`.

---

## 12. Implementation Sequence

1. Implement `_run_intake_specialist()`, `_run_policy_specialist()` (PII-isolated), and `_run_governance_risk_specialist()` in `multi_agent.py`.
2. Build `run_multi_agent_investigation()` Supervisor with `_handoff()`, `max_handoffs` cap, and `STOP_SPECIALIST_FAILURE:{to_agent}` containment.
3. Build `compare_three_workflows()` running Deterministic, Single-Agent, and Multi-Agent side-by-side.
4. Wire `POST /api/v1/multi-agent/investigate` (with `MULTI_AGENT_INVESTIGATION_COMPLETED` audit logging) and `POST /api/v1/workflows/compare` in `main.py`.
5. Lock 7 tests in `test_multi_agent.py` and 6-case 3-way benchmark in `eval_multi_agent_sprint7.py`.

---

## 13. Integration Points

* **Upstream:** Swagger UI, `api-demo.html`, and Hugging Face Space Tab 1 (*Live 3-Way Workflow Comparison*).
* **Internal:** Reuses Sprint 2 (`classification`, `extraction`, `validation`), Sprint 5 (`rag` PII/injection/verifier), and Sprint 6 (`MCPToolGateway`, `HIGH_VALUE_CLAIM_THRESHOLD`, `single_agent`).
* **Audit Trail:** `main.py` logs `MULTI_AGENT_INVESTIGATION_COMPLETED` with `trace_id`, `handoffs_executed`, `specialists_invoked`, `failed_agent`, `approval_required`, and `policy_agent_received_raw_text`.

---

## 14. Challenges, Root Causes & Principal-Level Code Audit Catches

* **Code Audit Catch #1 — `governance_risk_specialist` Still Receives Raw `text`:** While `policy_specialist` is strictly PII-isolated (`"text" not in policy_agent_input_keys`), `governance_risk_specialist` still receives raw `text` to run `scan_prompt_injection()` and `_detect_unsafe_action_requests()`. This is intentional (security scanning needs full text), so always describe PII isolation accurately as **Policy-Specialist PII Isolation** rather than claiming zero specialists see raw text.
* **Code Audit Catch #2 — No Retry or Wall-Clock Timeout in `multi_agent.py`:** Unlike `single_agent.py` (which has 1x transient retry and `timeout_seconds`), `multi_agent.py` focuses on `max_handoffs` and immediate failure containment. In production, adding per-hop timeouts and 1x read-only retry inside `_handoff()` would unify resilience across both agent architectures.
* **Avoiding Multi-Agent Over-Engineering:** The 3-way benchmark empirically proved that Multi-Agent adds `3` handoffs and slight latency overhead (`9.17 ms` vs. `7.99 ms`) with the *same* `100%` routing accuracy as Single-Agent—making **cross-agent PII isolation** the sole justified trigger for adopting Multi-Agent.

---

## 15. Design Decisions & Alternatives

* **Decision 1 — Supervisor–Specialist over Peer-to-Peer Agent Mesh:** Chosen because a central Supervisor guarantees deterministic handoff caps (`max_handoffs`), clean failure attribution (`failed_agent`), and auditable `handoff_log`s.
* **Decision 2 — Scoped Dict Envelopes over Shared Global Memory:** Chosen so `policy_specialist` physically cannot read `raw_text` or PII keys—enforcing least-privilege data access in code.
* **Decision 3 — Honest Architectural Recommendation:** Explicitly recommending Single-Agent + MCP as the default governed AI pattern and reserving Multi-Agent only for strict PII-isolation or independent compliance sign-off requirements.

---

## 16. Testing & Actual Results

* **Directly Verified in `backend/tests/test_multi_agent.py` (7 Tests):**
  1. `test_multi_agent_completes_clean_claim_with_full_handoff_log` (`3` handoffs, `approval_required=False`, `MULTI_AGENT_INVESTIGATION_COMPLETED` audited)
  2. `test_multi_agent_prevents_cross_agent_pii_leakage_to_policy_specialist` (`policy_agent_received_raw_text is False`, `"text" not in keys`, all 4 PII types stripped)
  3. `test_multi_agent_govtech_marathi_requires_officer_approval` (`GOVTECH_POLICY`, `approval_required=True`)
  4. `test_multi_agent_blocks_injection_and_mutating_intent` (`approve_claim_payout` blocked, `detected=True`)
  5. `test_multi_agent_enforces_max_handoffs_coordination_cap` (`max_handoffs=1` → `STOP_MAX_HANDOFFS_EXCEEDED`)
  6. `test_multi_agent_contains_specialist_failure_with_accountability` (`broken_rag` → `failed_agent == "policy_specialist"`, `degraded_human_review`)
  7. `test_workflows_compare_returns_all_three_architectures` (`0` vs `1` vs `4` agents, `3` handoffs, identical `document_type`)
* **Reported Results (`PROJECT_STATUS.md` & `eval_multi_agent_sprint7.py`):**
  * Sprint 7 (`a7e6391`) brought repo to `44/44` pytest.
  * **3-Way Comparison:** Deterministic (`66.7%` routing, `0%` attack catch, `<1 ms`, `0%` PII isolation) vs. Single-Agent (`100%` routing, `100%` attack catch, `7.99 ms`, `0%` PII isolation) vs. Multi-Agent (`100%` routing, `100%` attack catch, `9.17 ms`, **`100%` cross-agent PII isolation**).

---

## 17. Security & Governance Controls

* **Verified Controls:** Scoped PII-stripped `policy_envelope` (`100%` cross-agent PII isolation for `policy_specialist`), read-only `MCPToolGateway` (`403` on writes), `max_handoffs` coordination cap, per-specialist failure containment (`failed_agent`), `MULTI_AGENT_INVESTIGATION_COMPLETED` audit trail.
* **Open Production Gaps:** `AUTH-01` (verified per-agent service identities/JWTs), physical process/container isolation for untrusted specialists, per-hop wall-clock timeouts.

---

## 18. Known Limitations

* **In-Process Memory Sharing:** All 4 agents run in the same Python process for PoV simplicity; production zero-trust isolation would run `policy_specialist` in a separate container/service.
* **No Per-Hop Timeout or Retry Yet:** Unlike `single_agent.py`, `multi_agent.py` does not yet enforce `timeout_seconds` or 1x transient retry inside `_handoff()`.
* **Static Supervisor Graph:** The 3-hop sequence is deterministic (`$0.00` spend); dynamic LLM-driven supervisor routing requires the exact same `max_handoffs` and envelope controls built here.

---

## 19. Business Value

* **Eliminates Multi-Agent Hype Risk:** Gives leadership an empirical 3-way rubric—saving engineering teams from building unnecessary multi-agent complexity when Single-Agent + MCP suffices.
* **Solves CISO Privacy Objections:** Proves concretely in code and audit logs that policy-retrieval agents can operate with zero access to raw citizen or policyholder PII.

---

## 20. Client Explanation (Executive & Operations)

*"In Sprint 7, we built a Supervisor–Specialist multi-agent team and ran a head-to-head 3-way benchmark against our Rules-Only and Single-Agent designs. The data is crystal clear: Rules-Only is fastest for routine low-risk intake; Single-Agent + MCP is the right default for governed AI; and Multi-Agent earns its extra handoffs specifically when your CISO requires strict PII isolation—ensuring the Policy Specialist never sees raw Aadhaar, PAN, email, or phone data."*

---

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **When would you tell a client NOT to use a Multi-Agent architecture?** *(Tests executive discipline—citing Sprint 7's 3-way benchmark showing Single-Agent + MCP already achieves 100% routing and attack catch with zero handoff overhead.)*
2. **How does your Multi-Agent design prove cross-agent PII isolation to an auditor?** *(Tests scoped `policy_envelope`, `received_keys`, `stripped_for_isolation`, and `policy_agent_received_raw_text=False` logged in `audit_events`.)*
3. **What happens if `policy_specialist` crashes mid-investigation?** *(Tests failure containment: `STOP_SPECIALIST_FAILURE:policy_specialist`, `failed_agent` attribution, `degraded_human_review`, and fail-closed `approval_required=True`.)*

---

## 22. Lessons Learned

* **Multi-Agent Must Earn Its Complexity Empirically:** Benchmarking all 3 architectures on the same 6 cases turned an opinion ("Multi-Agent is better") into an architectural decision record backed by latency, routing, and PII-isolation data.
* **Accountability Matters as Much as Accuracy:** Logging `failed_agent` and `handoff_log` turns opaque multi-agent failures into clear, actionable operational alerts.

---

## 23. Evidence References

* **Verified Directly:** `backend/app/services/multi_agent.py`, `backend/tests/test_multi_agent.py`, `backend/scripts/eval_multi_agent_sprint7.py`, `backend/app/main.py`, `backend/app/models.py`, `README.md`, `PROJECT_STATUS.md`.
* **Reported:** Commit `a7e6391` (`44/44` pytest), `docs/testing/sprint7_3way_eval_report.json` (`100%` cross-agent PII isolation, `9.17 ms` mean), live Hugging Face Space Tab 1 3-way comparison.