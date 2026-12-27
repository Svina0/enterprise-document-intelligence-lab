# 04 — Solution Architecture (Sprint 4 Increment 2)

## System Context & Trust Boundaries
```mermaid
flowchart LR
    U[Intake User / Reviewer] -->|HTTP Multipart or JSON| API[FastAPI Ingestion Boundary]
    subgraph TB1[Trust Boundary 1: Upload Hardening & Local OCR]
        API --> GUARD[10MB Cap + Magic-Byte Check + 20MP Pixel Guard]
        GUARD --> OCR[Tesseract 5.5.6 OCR / pypdf / UTF-8]
    end
    subgraph TB2[Trust Boundary 2: Deterministic Rules & Governance]
        OCR --> CLS[Taxonomy Classifier ins-v1.0.0 / gov-mh-v1.0.0]
        CLS --> EXT[OCR-Resilient Regex Extractor EN + Marathi]
        EXT --> VAL[Validation & Mandatory GovTech Human Gate]
    end
    subgraph TB3[Trust Boundary 3: Persistence & Audit]
        VAL --> DB[(Local SQLite: documents, reviews, audit_events)]
    end
    VAL -->|Review Required| REV[Human Review Queue]
    REV -->|Decision| DB
```
## Sprint 5 — Grounded RAG & Retrieval Governance Architecture
```mermaid
flowchart LR
    DOC[Incoming Document / OCR Text] --> INJ[OWASP LLM01 Prompt-Injection Scanner]
    DOC --> PII[PII Redaction Boundary]
    PII --> RET[Hybrid Retriever: BM25 + Word/Char-3gram TF-IDF]
    KB[(Synthetic KB v1: Insurance + GovTech)] --> ACL[Domain & Access-Level ACL Filter]
    ACL -->|standard only| RET
    RET --> TOOL[Read-Only Tool Gateway: lookup_domain_rules]
    TOOL --> VER[Citation & Groundedness Verifier]
    INJ -->|Injection Detected| HITL[Mandatory Human Review Gate]
    VER -->|Low Groundedness or GovTech| HITL
    VER --> AUD[(SQLite Audit: GROUNDED_ANALYSIS_COMPLETED)]
```
## Sprint 6 — Controlled Single-Agent & MCP Read-Only Tool Architecture
```mermaid
sequenceDiagram
    participant Client
    participant Agent as Single-Agent Orchestrator (max_steps / timeout)
    participant Guard as Injection & Unsafe-Action Guard
    participant MCP as MCP Read-Only Tool Gateway
    participant Audit as SQLite Audit Log

    Client->>Agent: POST /api/v1/agent/investigate
    Agent->>Guard: Scan prompt injection + redact PII + check unsafe action intent
    Guard-->>MCP: Attempted mutating tool -> 403 BLOCKED_BY_MCP_GATEWAY
    loop Bounded Read-Only Steps (<= max_steps, <= timeout)
        Agent->>MCP: call_tool(check_dup / classify / extract / validate / rules / retrieve)
        MCP-->>Agent: tool output + latency_ms (1x retry on transient error)
    end
    Agent->>Audit: Record AGENT_INVESTIGATION_COMPLETED + full tool_call_trace
    Agent-->>Client: Findings + Human Approval Gate (Escalated or Ready)
```
## Sprint 7 — Multi-Agent Supervisor-Specialist Architecture & Isolation Boundary
```mermaid
flowchart TB
    REQ[POST /api/v1/multi-agent/investigate] --> SUP[Supervisor Agent: max_handoffs cap + Error Containment]
    SUP -->|Hop 1: Full intake envelope| S1[IntakeSpecialist: dup + classify + extract]
    S1 --> SUP
    SUP -->|Hop 2: PII-stripped redacted_query ONLY| S2[PolicySpecialist: rules + ACL RAG + citations]
    S2 --> SUP
    SUP -->|Hop 3: Findings + verification| S3[GovernanceRiskSpecialist: validate + injection + unsafe-action gate]
    S3 --> SUP
    SUP --> AUD[(SQLite Audit: MULTI_AGENT_INVESTIGATION_COMPLETED)]
    SUP --> HITL[Human Approval Gate]
```
## Sprint 8 — Deployment, LLMOps Telemetry & CI/CD Regression Gate Architecture
```mermaid
flowchart LR
    DEV[Developer Commit / PR] --> GH[GitHub Actions: ci_regression_gate.yml]
    GH --> GATE[run_regression_gate.py: 50 pytest + S5/S6/S7 Eval Thresholds]
    GATE -->|15/15 PASS| IMG[Docker Container: python:3.12-slim + Tesseract eng+mar]
    subgraph RUNTIME[Local / Pilot Container Runtime - Non-Root appuser]
        MW[HTTP Middleware: X-Trace-Id + Latency Telemetry] --> API[FastAPI v8.0.0 Endpoints]
        API --> REG[Versioned Taxonomies + prompt_registry_v1.json]
        API --> OPS[/api/v1/ops: versions, metrics, drift, readiness/]
        API --> DB[(SQLite: documents, reviews, audit_events, telemetry_events)]
    end
```
