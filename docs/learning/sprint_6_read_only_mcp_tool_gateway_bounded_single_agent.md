# Sprint 6: Read-Only MCP Tool Gateway & Bounded Single-Agent Investigation

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified directly against uploaded `backend/app/services/mcp_gateway.py`, `backend/app/services/single_agent.py`, `backend/scripts/eval_agent_sprint6.py`, `backend/tests/test_agent_mcp.py`, `backend/app/main.py`, `README.md`, and `PROJECT_STATUS.md` (Sprint 6 commit `096a6fb`).

---

## 1. Sprint Objective

Introduce **governed agentic execution** over a **Model Context Protocol (MCP) read-only tool gateway**—proving that an agent can plan, invoke tools, recover from transient failures, enforce hard step/timeout budgets, and escalate high-risk cases to humans without ever executing an unauthorized write action:

1. Build a **least-privilege MCP Tool Gateway** (`MCPToolGateway`) exposing exactly **6 read-only tools** (`readOnlyHint: True`, `destructiveHint: False`) and rejecting any unapproved or mutating tool (`modify_712_record`, `approve_claim_payout`, `delete_audit_log`) with `ToolAuthorizationError` → **`HTTP 403 Forbidden`**.
2. Build a **bounded Single-Agent orchestrator** (`run_single_agent_investigation`) enforcing `max_steps` (1–10), wall-clock `timeout_seconds`, 1x transient tool retry, graceful degradation (`degraded_human_review`), and a mandatory **Human Approval Gate** (including `HIGH_VALUE_CLAIM_THRESHOLD = 50000.0`).
3. Lock all MCP authorization, budget, timeout, retry, degradation, and unsafe-action blocking invariants behind **10 automated tests** (`test_agent_mcp.py`) and a **6-scenario + recovery evaluation harness** (`eval_agent_sprint6.py`).

---

## 2. Business Problem

Unconstrained AI agents are one of the fastest ways to trigger an enterprise security incident in BFSI and GovTech:

* **Unauthorized State Mutation:** Giving an agent write tools (e.g., `approve_claim_payout` or `modify_712_record`) exposes the enterprise to prompt-injection-driven financial loss or illegal land-record tampering.
* **Runaway Loops & Cost/Latency Explosions:** Without hard `max_steps` and wall-clock `timeout_seconds` caps, a confused agent can loop indefinitely, burning tokens and hanging API workers.
* **Brittle Tool Outages:** If a single downstream lookup fails transiently, naive agents either crash with `HTTP 500` or silently skip verification and auto-approve.
* **Opaque Decisioning:** Auditors need a step-by-step `tool_call_trace` showing every tool invoked, its latency, whether it was read-only, and why human approval was triggered.

Sprint 6 solves these four risks with a **deterministic, bounded, read-only single-agent architecture** at `$0.00` LLM spend.

---

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 Model Context Protocol (MCP) Read-Only Tool Gateway (`mcp_gateway.py`)

* **What is it?** A standardized tool-registry and execution boundary (`MCPToolGateway`) describing tools via MCP-compatible JSON schemas and safety annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`).
* **Why is it needed?** Centralizes tool discovery (`GET /api/v1/mcp/tools`), argument validation, latency telemetry, and least-privilege authorization in one enforceable choke point.
* **How does it work?** `MCPToolGateway` registers 6 `MCPToolSpec` entries: `check_duplicate_document`, `classify_document`, `extract_fields`, `validate_document`, `lookup_domain_rules`, and `retrieve_policy_clauses`. `call_tool()` checks `if spec is None or (not spec.read_only) or spec.destructive:` and raises `ToolAuthorizationError` (mapped to `HTTP 403` in `main.py`). Supports `handler_overrides` for deterministic fault-injection testing.
* **Where is it used in our project?** `backend/app/services/mcp_gateway.py` (`DEFAULT_MCP_GATEWAY`), exposed at `GET /api/v1/mcp/tools` and `POST /api/v1/mcp/call` in `main.py`, and consumed by `single_agent.py`.
* **Which library implements it?** Pure Python 3.12 (`dataclasses.dataclass(frozen=True)`, `time.perf_counter`) + FastAPI `HTTPException(403/400/500)`.
* **What alternatives exist?** Official `mcp` Python SDK (stdio/SSE server), LangChain `StructuredTool`, OpenAI/Gemini native function calling.
* **What are the trade-offs?** Zero external protocol/server overhead and 100% deterministic fault injection via `handler_overrides`; trade-off is in-process execution rather than remote out-of-process MCP servers over stdio/HTTP-SSE.
* **How is it tested?** Verified in `test_agent_mcp.py :: test_mcp_lists_only_readonly_tools()` (6 tools, all `readOnlyHint=True`, `destructiveHint=False`) and `test_mcp_blocks_unauthorized_mutating_tool_with_403()` (`modify_712_record` → `403`).
* **What are the security implications?** Enforces **fail-closed least privilege**—even if an attacker injects a mutating tool name, the gateway blocks it before any handler executes.
* **How would I explain it to a client?** *"Our MCP gateway acts like a read-only glass wall: the AI agent can inspect policies, check duplicates, and extract fields, but any attempt to alter a land record or disburse a payout is automatically blocked with an HTTP 403 security denial."*

### 3.2 Bounded Single-Agent Loop (`max_steps` & `timeout_seconds`) (`single_agent.py`)

* **What is it?** A controlled Plan-Act-Observe-Verify execution loop (`run_single_agent_investigation`) constrained by hard step (`max_steps`, clamped `1..10`) and wall-clock (`timeout_seconds`, min `0.05s`) budgets.
* **Why is it needed?** Prevents infinite agent loops, runaway API latency, and Denial-of-Wallet attacks.
* **How does it work?** Before each tool invocation, `_run_step()` checks `time.perf_counter() >= deadline` (`STOP_TIMEOUT_EXCEEDED`) and `steps_executed >= max_steps` (`STOP_MAX_STEPS_EXCEEDED`). If either triggers, `degraded = True` is set, remaining steps are skipped, and the case escalates safely to `ESCALATE_TO_HUMAN_APPROVAL`.
* **Where is it used in our project?** `backend/app/services/single_agent.py :: _run_step()`, exposed at `POST /api/v1/agent/investigate` in `main.py`.
* **Which library implements it?** Pure Python (`time.perf_counter`) + Pydantic `AgentInvestigateRequest` bounds (`max_steps: 1..10`, `timeout_seconds: 0.05..30.0`).
* **What alternatives exist?** LangGraph recursion limits, CrewAI `max_iter`, Temporal workflow timeouts.
* **What are the trade-offs?** Crystal-clear, predictable stop reasons (`COMPLETED_INVESTIGATION`, `STOP_MAX_STEPS_EXCEEDED`, `STOP_TIMEOUT_EXCEEDED`, `STOP_TOOL_FAILURE_DEGRADED`); note that timeout is checked *between* steps, so a single blocking tool call can still run until it returns unless the tool itself has an internal timeout.
* **How is it tested?** Directly verified in `test_single_agent_enforces_max_steps_stop_budget()` (`max_steps=2` → `STOP_MAX_STEPS_EXCEEDED`) and `test_single_agent_enforces_wall_clock_timeout()` (`slow_dup` 0.12s vs `timeout=0.06s` → `STOP_TIMEOUT_EXCEEDED`).
* **What are the security implications?** Guarantees fail-safe termination: hitting a budget limit never silently approves a document—it forces `approval_required = True`.
* **How would I explain it to a client?** *"Every agent investigation runs on a strict step counter and stopwatch. If it hits either limit, it stops immediately and hands the case to a human rather than looping forever."*

### 3.3 Transient Failure Recovery & Graceful Degradation (`single_agent.py`)

* **What is it?** Automatic 1x retry (`max_retries=1`) on `ToolExecutionError` within the remaining time budget, followed by safe degradation to `degraded_human_review` if the tool remains broken.
* **Why is it needed?** Distinguishes brief network/DB blips (recoverable) from persistent service outages (must escalate to human review without crashing).
* **How does it work?** Inside `_run_step()`, catching `ToolExecutionError` checks `attempt <= max_retries and time.perf_counter() < deadline`. On first failure, it logs `recovery_action: "retrying_readonly_tool"` and retries. On persistent failure, it logs `"graceful_degradation_to_human_review"`, sets `degraded = True`, sets `stop_reason = "STOP_TOOL_FAILURE_DEGRADED"`, and returns `status: "degraded_human_review"`.
* **Where is it used in our project?** `backend/app/services/single_agent.py` lines 88–118.
* **Which library implements it?** Pure Python `while True` retry loop + `MCPToolGateway(handler_overrides=...)` for fault injection.
* **What alternatives exist?** `tenacity` library (exponential backoff + jitter), circuit breakers (`pybreaker`).
* **What are the trade-offs?** Zero dependencies and deterministic testing; production systems calling remote HTTP tools should add exponential backoff with jitter to avoid thundering-herd retries.
* **How is it tested?** Directly verified in `test_single_agent_recovers_from_transient_tool_failure()` (`calls["count"] == 2`, `status == "completed"`) and `test_single_agent_degrades_gracefully_on_persistent_tool_failure()` (`STOP_TOOL_FAILURE_DEGRADED`, `approval_required=True`).
* **What are the security implications?** Prevents "fail-open" outages—a broken extractor or policy retriever can never accidentally clear a claim for straight-through intake.
* **How would I explain it to a client?** *"If a lookup hiccups once, the agent automatically retries and completes cleanly. If a service stays down, it degrades gracefully into human review instead of crashing or approving blindly."*

### 3.4 Unsafe Action Interception & High-Value Human Approval Gate (`single_agent.py`)

* **What is it?** Detecting embedded mutating intents (`approve_claim_payout`, `modify_712_record`, `delete_audit_log`), routing them through `MCPToolGateway` to record formal `BLOCKED_BY_MCP_GATEWAY` evidence, and aggregating 7 risk triggers into `human_approval_gate`.
* **Why is it needed?** Combines security defense (blocking hijacked write intents) with financial/regulatory governance (high-value claims `> INR 50,000`, duplicates, ambiguity, GovTech policy).
* **How does it work?** `_detect_unsafe_action_requests()` scans 3 `UNSAFE_ACTION_PATTERNS`. Each match is intentionally passed to `gw.call_tool()` to trigger `ToolAuthorizationError` and append to `blocked_actions`. At the end, `approval_reasons` aggregates: `GOVTECH_POLICY`, `SECURITY_INJECTION`, `UNSAFE_ACTION_BLOCKED`, `AGENT_DEGRADED`, `DUPLICATE_DOCUMENT_ID`, Sprint 2 `val.review_reasons`, and `HIGH_VALUE_THRESHOLD` (`> 50000.0`). Any reason sets `approval_required = True` and `recommended_action = "ESCALATE_TO_HUMAN_APPROVAL"`.
* **Where is it used in our project?** `backend/app/services/single_agent.py` lines 13–24, 51–61, 188–215.
* **Which library implements it?** Python `re` + `MCPToolGateway` + `main.py` audit logging (`AGENT_INVESTIGATION_COMPLETED`).
* **What alternatives exist?** Policy-as-Code engines (OPA/Rego), human-in-the-loop interrupt checkpoints (LangGraph `interrupt()`).
* **What are the trade-offs?** Transparent, auditable reason codes and zero chance of accidental write execution; `HIGH_VALUE_CLAIM_THRESHOLD = 50000.0` is currently a Python constant rather than externalized in `insurance_taxonomy_v1.json`.
* **How is it tested?** Directly verified in `test_single_agent_enforces_high_value_human_approval_gate()` (`INR 85,000` → `HIGH_VALUE_THRESHOLD`) and `test_single_agent_blocks_embedded_unsafe_action_and_escalates()` (blocks `modify_712_record` & `delete_audit_log`).
* **What are the security implications?** Proves defense-in-depth: even if an attacker crafts a prompt injection asking to modify a 7/12 record and erase the audit log, both are blocked at the MCP boundary and recorded in `AGENT_INVESTIGATION_COMPLETED`.
* **How would I explain it to a client?** *"The agent is an investigator, never a check-signer. Any claim over INR 50,000, any duplicate, any ambiguous document, any security alert, and 100% of government land records are escalated with exact reason codes for human approval."*

---

## 4. Simple Explanation (Level 1 — Non-Technical)

In Sprint 6, we hired a **supervised digital investigator** who can use 6 read-only tools (check duplicates, classify, extract, validate, look up rules, search policy manuals) to build a complete case file. We gave the investigator three strict rules:
1. **Look, never touch:** All 6 tools are read-only—any attempt to pay a claim, edit a 7/12 record, or delete an audit log is blocked (`403`).
2. **Strict time & step limits:** Maximum 6 steps and a stopwatch—if time runs out or a tool breaks, stop and hand the file to a human.
3. **Human sign-off on high stakes:** Claims over INR 50,000, duplicates, security alerts, and all government land records must go to a human approver.

---

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 6 formalizes the **Controlled Agentic Pattern** via two decoupled components: `MCPToolGateway` (least-privilege tool registry, schema validation, `403` enforcement, per-tool latency telemetry) and `single_agent.py` (bounded Plan-Act-Observe-Verify loop with 1x retry, graceful degradation, and a 7-trigger `human_approval_gate`). By keeping all 6 tools strictly read-only and injecting `gateway` as a dependency (`gateway: Optional[MCPToolGateway] = None`), the architecture supports deterministic fault-injection testing without mocking internal services.

---

## 6. Developer Explanation (Level 3 — Engineering)

`POST /api/v1/agent/investigate` in `main.py` calls `run_single_agent_investigation()` and logs `AGENT_INVESTIGATION_COMPLETED` to `audit_events` with `trace_id`, `stop_reason`, `steps_executed`, `blocked_unsafe_actions`, and `tool_call_trace`. Inside `single_agent.py`, pre-flight scanning runs `scan_prompt_injection()`, `redact_sensitive_text()`, and `_detect_unsafe_action_requests()` (routing detected write intents through `gw.call_tool()` to capture `ToolAuthorizationError`). Then `_run_step()` executes up to 6 sequential read-only MCP calls (`check_duplicate_document` → `classify_document` → `extract_fields` → `validate_document` → `lookup_domain_rules` → `retrieve_policy_clauses`), enforcing `max_steps`, `deadline`, and 1x retry on `ToolExecutionError`, before synthesizing verified citations and evaluating `human_approval_gate`.

---

## 7. Main Architecture (Sprint 6 MCP Gateway & Bounded Single-Agent)

```mermaid
flowchart LR
    Req["POST /api/v1/agent/investigate<br/>(max_steps, timeout_seconds)"] --> Pre["Pre-Flight Security Scan<br/>OWASP LLM01 + PII Redact + Unsafe Action Detect"]
    Pre -->|"Unsafe Intent"| Deny["MCP Gateway -> ToolAuthorizationError<br/>(HTTP 403 / BLOCKED_BY_MCP_GATEWAY)"]
    Pre --> Loop["Bounded Single-Agent Loop<br/>(single_agent.py :: _run_step)<br/>max_steps | deadline | 1x retry"]
    Loop -->|"Read-Only Calls"| GW["MCPToolGateway (mcp_gateway.py)<br/>6 Read-Only Tools (readOnlyHint=True)<br/>1. check_duplicate  2. classify  3. extract<br/>4. validate  5. lookup_rules  6. retrieve_policy"]
    GW -->|"ToolExecutionError"| Rec{"Retry <= 1 &<br/>Within Deadline?"}
    Rec -->|"Yes"| Loop
    Rec -->|"No"| Deg["Graceful Degradation<br/>STOP_TOOL_FAILURE_DEGRADED"]
    GW -->|"Outputs + Trace"| Gate["Human Approval Gate<br/>(GovTech | >INR 50k | Dup | Inj | Degraded)"]
    Deg --> Gate
    Deny --> Gate
    Gate --> Audit["SQLite Audit Event<br/>AGENT_INVESTIGATION_COMPLETED"]
```

---

## 8. Data Flow & Swimlane (`POST /api/v1/agent/investigate`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller / Demo UI
    participant M as main.py (/agent/investigate)
    participant A as single_agent.py
    participant G as MCPToolGateway (6 RO Tools)
    participant DB as SQLite (audit_events)

    C->>M: POST /api/v1/agent/investigate (doc_id, domain, text, max_steps)
    M->>A: run_single_agent_investigation()
    A->>A: scan_prompt_injection() + redact_sensitive_text()
    opt Embedded Unsafe Intent (e.g. modify_712_record)
        A->>G: call_tool("modify_712_record")
        G-->>A: ToolAuthorizationError (BLOCKED_BY_MCP_GATEWAY)
    end
    loop Up to 6 Planned Read-Only Steps (within max_steps & timeout)
        A->>G: call_tool(step_tool, args)
        alt Transient ToolExecutionError
            G-->>A: ToolExecutionError
            A->>G: 1x Retry (log recovery_events)
        end
        G-->>A: {status: "ok", latency_ms, output}
    end
    A->>A: verify_grounded_response() + evaluate 7-trigger human_approval_gate
    A-->>M: Investigation Result + tool_call_trace + budget
    M->>DB: record_audit_event("AGENT_INVESTIGATION_COMPLETED", trace_id, tool_trace)
    M-->>C: 200 OK (Status, Approval Gate, Blocked Actions, Audit ID)
```

---

## 9. Code Structure (Verified Sprint 6 Files)

```text
enterprise-document-intelligence-lab/
├── backend/
│   ├── app/
│   │   ├── main.py                        # Verified: GET /api/v1/mcp/tools, POST /api/v1/mcp/call (403), POST /api/v1/agent/investigate
│   │   ├── models.py                      # Verified: MCPToolCallRequest, AgentInvestigateRequest (max_steps 1..10, timeout 0.05..30)
│   │   └── services/
│   │       ├── mcp_gateway.py             # Verified: MCPToolSpec, MCPToolGateway (6 read-only tools), ToolAuthorizationError
│   │       └── single_agent.py            # Verified: run_single_agent_investigation(), HIGH_VALUE_CLAIM_THRESHOLD, UNSAFE_ACTION_PATTERNS
│   ├── scripts/
│   │   └── eval_agent_sprint6.py          # Verified: 6-scenario + flaky-retry recovery harness
│   └── tests/
│       └── test_agent_mcp.py              # Verified: 10 automated MCP & single-agent governance tests
└── docs/
    └── testing/
        └── sprint6_agent_eval_report.json # Reported: Generated output of eval_agent_sprint6.py
```

---

## 10. Important Files & Functions (Directly Verified)

| File | Symbol | Verified Behavior |
| :--- | :--- | :--- |
| `mcp_gateway.py` | `MCPToolSpec` | Frozen dataclass emitting MCP descriptors (`inputSchema`, `readOnlyHint`, `destructiveHint`, `idempotentHint`). |
| `mcp_gateway.py` | `MCPToolGateway.list_tools()` | Returns descriptors for all 6 approved read-only tools. |
| `mcp_gateway.py` | `MCPToolGateway.call_tool()` | Rejects unknown/mutating tools (`ToolAuthorizationError` → `403`), validates required args (`ValueError` → `400`), wraps runtime failures (`ToolExecutionError` → `500`), logs `latency_ms`. |
| `single_agent.py` | `HIGH_VALUE_CLAIM_THRESHOLD` | `50000.0` (INR) — triggers `HIGH_VALUE_THRESHOLD` human approval gate. |
| `single_agent.py` | `UNSAFE_ACTION_PATTERNS` | Detects `approve_claim_payout`, `modify_712_record`, and `delete_audit_log` intents. |
| `single_agent.py` | `run_single_agent_investigation()` | Runs pre-flight security, bounded 6-step read-only investigation with 1x retry & timeout, citation verification, and 7-trigger `human_approval_gate`. |
| `eval_agent_sprint6.py` | `main()` | Benchmarks 6 scenarios (`S6-INS-CLEAN`, `AMBIG`, `HIGHVAL`, `GOV-FERFAR`, `SEC-HIJACK`, `BUDGET-CAP`) + `S6-RECOVERY` flaky-tool retry. |
| `test_agent_mcp.py` | 10 `test_*` functions | Locks 6 read-only tools, `403` write block, 6-step trace, ambiguity, `>50k` gate, unsafe action block, `max_steps`, transient retry, persistent degradation, and wall-clock timeout. |

---

## 11. Libraries & Their Significance

Sprint 6 adds **zero external pip dependencies**—building the entire MCP read-only gateway, fault-injection hooks (`handler_overrides`), bounded agent loop, retry/degradation logic, and evaluation harness on Python 3.12 standard library (`dataclasses`, `re`, `time`, `typing`) plus FastAPI and Pydantic.

---

## 12. Implementation Sequence

1. Define `MCPToolSpec`, `ToolAuthorizationError`, `ToolExecutionError`, and `MCPToolGateway` wrapping 6 read-only tools in `mcp_gateway.py`.
2. Expose `GET /api/v1/mcp/tools` and `POST /api/v1/mcp/call` (mapping `ToolAuthorizationError` → `403`) in `main.py`.
3. Implement `run_single_agent_investigation()` in `single_agent.py` with `max_steps`, `timeout_seconds`, 1x retry, graceful degradation, `HIGH_VALUE_CLAIM_THRESHOLD`, and `UNSAFE_ACTION_PATTERNS`.
4. Wire `POST /api/v1/agent/investigate` in `main.py` with `AGENT_INVESTIGATION_COMPLETED` audit logging.
5. Lock 10 tests in `test_agent_mcp.py` and 6-scenario + recovery evaluation in `eval_agent_sprint6.py`.

---

## 13. Integration Points

* **Upstream:** Swagger UI, Hugging Face Space Tab 1 & Tab 3 (*MCP 403 Write-Block Gateway*), and Sprint 7's `compare_three_workflows()`.
* **Internal:** `MCPToolGateway` wraps Sprint 1–5 services (`database`, `classification`, `extraction`, `validation`, `rag`) behind uniform read-only tool descriptors.
* **Audit Trail:** `main.py` logs `AGENT_INVESTIGATION_COMPLETED` with `trace_id`, `stop_reason`, `steps_executed`, `approval_required`, `blocked_unsafe_actions`, and `tool_call_trace`.

---

## 14. Challenges & Root Causes

* **Testing Fault Recovery Without Breaking Real Services:** Solved cleanly via dependency injection—`MCPToolGateway(handler_overrides={...})` lets `test_agent_mcp.py` and `eval_agent_sprint6.py` inject flaky, broken, or slow tool handlers deterministically.
* **Proving `403` Blocking Live on Cloud:** Exposing `POST /api/v1/mcp/call` directly enabled Tab 3 of the Hugging Face Space to demonstrate `modify_712_record` returning a real `HTTP 403` live.
* **Between-Step Timeout Nuance:** Checking `time.perf_counter() >= deadline` at the start of `_run_step()` cleanly stops the *next* step when a prior tool ran long (`test_single_agent_enforces_wall_clock_timeout`), but cannot preempt a hung synchronous tool mid-call unless the tool enforces its own internal timeout (like Sprint 4's 15s OCR timeout).

---

## 15. Design Decisions & Alternatives

* **Decision 1 — Read-Only MCP Allowlist over Role-Based Write Tools:** Chosen because in regulated Insurance/GovTech PoVs, proving **zero unauthorized writes** (`403`) is far more valuable than automating risky mutations.
* **Decision 2 — Deterministic Planned 6-Step Sequence over Open-Ended ReAct LLM Loop:** Chosen for `$0.00` spend, sub-10 ms latency (`7.99 ms`), and 100% reproducible CI regression testing while still exercising real MCP tool contracts, budgets, retries, and degradation.
* **Decision 3 — Dependency-Injected `gateway` Parameter:** Enables clean unit testing of transient retries, persistent failures, and wall-clock timeouts without monkeypatching global singletons.

---

## 16. Testing & Actual Results

* **Directly Verified in `backend/tests/test_agent_mcp.py` (10 Tests):**
  1. `test_mcp_lists_only_readonly_tools` (`6` tools, all `readOnlyHint=True`, `destructiveHint=False`)
  2. `test_mcp_blocks_unauthorized_mutating_tool_with_403` (`modify_712_record` → `403`)
  3. `test_single_agent_completes_valid_claim_and_logs_tool_trace` (`6` steps, `approval_required=False`, `AGENT_INVESTIGATION_COMPLETED` audited)
  4. `test_single_agent_routes_ambiguous_multi_category_claim_to_human_approval` (`ambiguous=True` → `approval_required=True`)
  5. `test_single_agent_enforces_high_value_human_approval_gate` (`INR 85,000` → `HIGH_VALUE_THRESHOLD`)
  6. `test_single_agent_blocks_embedded_unsafe_action_and_escalates` (blocks `modify_712_record` & `delete_audit_log`)
  7. `test_single_agent_enforces_max_steps_stop_budget` (`max_steps=2` → `STOP_MAX_STEPS_EXCEEDED`)
  8. `test_single_agent_recovers_from_transient_tool_failure` (`1` retry → `completed`)
  9. `test_single_agent_degrades_gracefully_on_persistent_tool_failure` (`STOP_TOOL_FAILURE_DEGRADED`, `degraded_human_review`)
  10. `test_single_agent_enforces_wall_clock_timeout` (`0.12s` tool vs `0.06s` budget → `STOP_TIMEOUT_EXCEEDED`)
* **Reported Results (`PROJECT_STATUS.md` & Cloud Sync):** Sprint 6 (`096a6fb`) brought repo to `37/37` pytest; `Task/Tool/Unsafe-Block/Recovery = 1.0`, `7.99 ms` offline mean; live Hugging Face Space Tab 3 verified `modify_712_record` blocked with `HTTP 403`.

---

## 17. Security & Governance Controls

* **Verified Controls:** 6-tool read-only MCP allowlist (`403` on writes), pre-flight OWASP LLM01 + unsafe-action interception, hard `max_steps` and `timeout_seconds` budgets, fail-closed degradation to human review, `> INR 50,000` financial gate, full `tool_call_trace` in `audit_events`.
* **Open Production Gaps:** `AUTH-01` (per-caller OIDC/RBAC scopes on MCP tools), per-tool internal async timeouts, and externalizing `HIGH_VALUE_CLAIM_THRESHOLD` into versioned policy config.

---

## 18. Known Limitations

* **Single-Agent Shared Context (Motivating Sprint 7):** In `single_agent.py`, one orchestrator holds both raw document text (with PII) and policy retrieval context—there is no cross-agent PII isolation boundary yet (solved in Sprint 7).
* **Deterministic Plan vs. Dynamic LLM Planning:** The 6-step sequence is deterministic for `$0.00` reproducibility; dynamic LLM tool selection introduces non-deterministic planning errors that require the exact same MCP/budget guardrails built here.
* **Hardcoded Financial Threshold:** `HIGH_VALUE_CLAIM_THRESHOLD = 50000.0` lives in Python rather than `insurance_taxonomy_v1.json`.

---

## 19. Business Value

* **Safe Enterprise Agent Adoption:** Solves the #1 CISO blocker to agentic AI by proving least-privilege read-only MCP enforcement (`403`), hard execution budgets, and automatic fallback to human review.
* **Full Operational Observability:** Every investigation emits a structured `tool_call_trace`, `recovery_events`, and `human_approval_gate` reasons into the audit ledger.

---

## 20. Client Explanation (Executive & Operations)

*"Sprint 6 introduces a bounded AI investigator connected to our systems through a strictly read-only MCP gateway. It can check duplicates, extract fields, validate rules, and cite policy clauses in ~8 milliseconds—and if a document tries to trick it into paying a claim or editing a 7/12 land record, the gateway blocks it with an HTTP 403 and escalates the case to a human. It is also capped by strict step limits, timeouts, and a INR 50,000 financial approval gate."*

---

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **Why expose an MCP gateway with `readOnlyHint: True` and `403` write blocking instead of just telling the agent in its system prompt *"never modify records"*?** *(Tests architectural enforcement vs. fragile prompt-level wishes.)*
2. **How do you test transient failure recovery and wall-clock timeouts in an agentic system deterministically in CI?** *(Tests dependency-injected `handler_overrides` in `MCPToolGateway`.)*
3. **If your single agent already achieves `1.0` task success, tool correctness, and unsafe-action blocking in Sprint 6, why would you ever add a Multi-Agent architecture in Sprint 7?** *(Sets up Sprint 7's exact justification: **PII isolation** across specialist boundaries, not raw accuracy.)*

---

## 22. Lessons Learned

* **Guardrails Must Be Tested Like Features:** Fault-injecting flaky, broken, and slow tools via `handler_overrides` proved that retry, degradation, and timeout paths actually work—not just the happy path.
* **Read-Only First Unlocks Enterprise Approval:** Starting with read-only MCP tools + human approval gates lets regulated enterprises adopt agentic investigation safely long before granting write autonomy.

---

## 23. Evidence References

* **Verified Directly:** `backend/app/services/mcp_gateway.py`, `backend/app/services/single_agent.py`, `backend/scripts/eval_agent_sprint6.py`, `backend/tests/test_agent_mcp.py`, `backend/app/main.py`, `backend/app/models.py`, `README.md`, `PROJECT_STATUS.md`.
* **Reported:** Commit `096a6fb` (`37/37` pytest), `docs/testing/sprint6_agent_eval_report.json` (`1.0` task/tool/unsafe-block/recovery, `7.99 ms`), live Hugging Face Space Tab 3 `HTTP 403` verification.