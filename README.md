# Enterprise Document Intelligence & Human Review Engine (v8.0.0)

[![Live Interactive Demo](https://img.shields.io/badge/Try%20Live%20Demo-Hugging%20Face%20Spaces-ff9d00?logo=huggingface&logoColor=white)](https://huggingface.co/spaces/Vinay025/enterprise-document-intelligence-lab)
[![Static Browser POC](https://img.shields.io/badge/Static%20POC-GitHub%20Pages-2563eb?logo=github)](https://svina0.github.io/enterprise-document-intelligence-lab/)
[![Tests](https://img.shields.io/badge/pytest-55%2F55%20passed-16a34a)](#testing--regression-gate)
[![CI Gate](https://img.shields.io/badge/CI%20Governance%20Gate-15%2F15%20passed-16a34a)](.github/workflows/ci_regression_gate.yml)

An independent, modular **Synthetic Proof of Value (PoV)** demonstrating governed document intelligence across **Insurance FNOL** and **Maharashtra GovTech (7/12 & Ferfar)** — combining hardened bilingual OCR (`eng+mar`), hybrid ACL-isolated RAG, read-only MCP tool execution, bounded single-agent and PII-isolated multi-agent workflows, human-in-the-loop review, and LLMOps telemetry.

### Live Demos
- **Live Interactive Working Demo (v8.0.0 — Recommended):** https://huggingface.co/spaces/Vinay025/enterprise-document-intelligence-lab
  *(Run live English/Marathi OCR uploads, 3-way workflow comparisons, prompt-injection defense, MCP `403` write-blocks, and LLMOps readiness directly in your browser — `$0.00` LLM spend.)*
- **Static Browser POC (Sprint 1 — Instant Load):** https://svina0.github.io/enterprise-document-intelligence-lab/
- **Local FastAPI Live Bridge:** `api-demo.html` (auto-connects to `http://127.0.0.1:8000` or `?api=<url>`)

> **Governance & Readiness Notice (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`):** This repository uses **100% synthetic data** only and is **not production-ready** (`production_ready: false`). Never upload real customer, policyholder, Aadhaar/PAN, or official citizen land records. Five enterprise blockers (`AUTH-01`, `NET-01`, `DATA-01`, `SEC-AV-01`, `PRIV-01`) are documented transparently in `docs/governance/09_Security_and_Governance.md` and `/api/v1/ops/readiness`.

---

## Architecture (Sprints 1–8 End-to-End)

```text
Hardened Upload / Text Intake (10 MB cap, magic-byte check, 20 MP guard, 15s OCR timeout)
  -> Domain-Aware Local OCR (Tesseract eng PSM 6 for Insurance; eng+mar raw PSM 4 for GovTech)
     -> Deterministic Classification & OCR-Resilient Regex Extraction (ins-v1.0.0 / gov-mh-v1.0.0)
        -> Hybrid BM25 + TF-IDF RAG (Domain/ACL Isolation, OWASP LLM01 Scan, PII Redaction, Citations)
           -> Controlled Single-Agent & Multi-Agent (Read-Only MCP Gateway, 403 Write Block, PII-Stripped Handoffs)
              -> Mandatory Human Review Gate + SQLite Audit Log + X-Trace-Id & Drift/Cost Telemetry
```

### Supported Domains
| Domain | Config File | Rule Version | Scope & Governance |
|---|---|---|---|
| **Insurance** | `backend/app/config/insurance_taxonomy_v1.json` | `ins-v1.0.0` | FNOL Claims, Policy Documents, New Business, Medical Bills; high-value (`> INR 50k`), ambiguity, and injection escalate to human review |
| **GovTech (Maharashtra)** | `backend/app/config/govtech_taxonomy_v1.json` | `gov-mh-v1.0.0` | 7/12 Extract (`७/१२`), Ferfar / Mutation (`फेरफार`), Sale Deed, Correction Request; Marathi Devanagari OCR + **mandatory human officer review (never auto-modifies land records)** |

---

## Key API Endpoints (`backend/app/main.py` — `v8.0.0`)

| Area | Method & Endpoint | Governance / Control |
|---|---|---|
| **Demo UI & Health** | `GET /`, `GET /health` | Serves upgraded `api-demo.html` + `X-Trace-Id` correlation |
| **Deterministic Pipeline** | `POST /api/v1/documents/{classify,extract,analyze,process}` | Duplicate ID guard (`409`), deterministic fallback, mandatory GovTech review |
| **Hardened Upload + OCR** | `POST /api/v1/documents/upload` | Rate-limited (`429`), 10 MB cap (`413`), magic-byte allowlist, fail-closed `mar` check |
| **Grounded Hybrid RAG** | `POST /api/v1/rag/retrieve`, `POST /api/v1/documents/analyze-grounded` | Domain/ACL isolation, prompt-injection scan, PII redaction, citation verifier |
| **MCP & Agentic Workflows** | `GET /api/v1/mcp/tools`, `POST /api/v1/mcp/call`, `POST /api/v1/agent/investigate` | Read-only MCP allowlist (`403` on writes), `max_steps`, timeout, retry & degradation |
| **Multi-Agent & Compare** | `POST /api/v1/multi-agent/investigate`, `POST /api/v1/workflows/compare` | PII-stripped specialist envelopes, `max_handoffs`, failure containment, 3-way compare |
| **Human Review & Audit** | `GET /api/v1/reviews`, `POST /api/v1/reviews/{id}/decision`, `GET /api/v1/audit/{doc_id}` | Single-finalization guard (`409`), `rule_version` & `trace_id` preserved |
| **LLMOps Observability** | `GET /api/v1/ops/{versions,metrics,drift,readiness}` | Prompt registry, p50/p95 latency, cost-cap alerts, drift detection, honest readiness |

---

## Run Locally & Testing / Regression Gate

### Windows Command Prompt
```cmd
pip install -r backendequirements.txt
set "PATH=%PATH%;C:\Program Files\Tesseract-OCR"
set "TESSDATA_PREFIX=%LOCALAPPDATA%\Tesseract-OCR	essdata"
python -m pytest -v
python backend\scriptsun_regression_gate.py
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

### Docker
```bash
docker compose up --build
```

Open **`http://127.0.0.1:8000/`** for the live interactive UI or **`http://127.0.0.1:8000/docs`** for Swagger UI.

---

## Documentation Pack (`docs/` & `PROJECT_STATUS.md`)
- **Program Tracker:** `PROJECT_STATUS.md`
- **Architecture & ADRs:** `docs/architecture/04_Architecture.md`, `05_Swimlane.md`, `06_Technology_Decisions.md` (ADR-001 to ADR-006), `07_Implementation_Guide.md`
- **Testing, Benchmarks & Research:** `docs/testing/08_Testing_and_Evaluation.md`, `13_Research_Notes.md`, `17_Sprint_Evidence_Register.md`, `sprint4`–`sprint8` JSON eval reports
- **Security & Governance:** `docs/governance/09_Security_and_Governance.md`

---

## Verified Sprint Summary (Sprints 1–8 + Public Demo)
- **Sprints 1–3:** Browser POC (`index.html`), FastAPI + SQLite foundation, dual-domain taxonomies, human review, audit trail, deterministic AI fallback (`10/10` tests).
- **Sprint 4 (Inc 1 & 2):** Hardened upload security, domain-aware Tesseract `eng+mar` OCR, Devanagari regex upgrades, ablation harness (`18/18` tests; Insurance `50% -> 100%`, local Marathi `87.5% -> 100%`).
- **Sprint 5:** Synthetic dual-domain KB, hybrid BM25+TF-IDF RAG, ACL isolation, OWASP LLM01 & PII guards, citation verification (`27/27` tests; `1.0` Recall@3/Citation/Groundedness, `0` leaks).
- **Sprint 6:** Read-only MCP gateway (6 tools, `403` write-block) & bounded single-agent loop (`37/37` tests; `1.0` task/tool/unsafe-block/recovery).
- **Sprint 7:** Supervisor-Specialist multi-agent PII isolation, failure containment, and empirical 3-way comparison (`44/44` tests; `100%` cross-agent PII isolation).
- **Sprint 8 & Public Demo Hardening:** `X-Trace-Id` tracing, prompt registry, drift/cost-cap ops API, per-IP rate limiting (`429`), storage auto-prune, Docker, GitHub Actions CI (`55/55` tests, **`15/15` CI gates passing**), and live Gradio deployment on Hugging Face Spaces.
