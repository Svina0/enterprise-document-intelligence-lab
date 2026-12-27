# PROJECT_STATUS.md — Enterprise Document Intelligence & Human Review Engine

> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`). Not production-ready; zero confidential employer, customer, or citizen records used.

## Milestone Tracker (Sprints 1–8)

| Sprint | Objective | Status | Verified Tests / Evidence | Key Commit / Artifact |
|---|---|---|---|---|
| **Sprint 1** | FastAPI foundation, Pydantic schemas, SQLite, versioned taxonomies, duplicate ID guard | **VERIFIED** | Baseline `test_api.py` | Prior baseline |
| **Sprint 2** | Deterministic classification, regex extraction, validation rules, human review, audit log | **VERIFIED** | Baseline `test_api.py` | Prior baseline |
| **Sprint 3** | Optional Gemini adapter, deterministic fallback, ASGI lifespan, AUDIT-001, EXTRACT-001 | **VERIFIED** | `10/10` pytest | `de4bb76` |
| **Sprint 4 (Inc 1)** | Local TXT/PDF/Image upload + Tesseract `eng+mar` OCR | **VERIFIED** | Verified at CP1 | `ab8a34e` |
| **Sprint 4 (Inc 2)** | Upload security hardening, domain-aware OCR PSM, Marathi regexes, ablation harness, ADR-001/002 | **VERIFIED** | `18/18` pytest; Insurance `50%->100%` (`-39.1%` latency); GovTech Marathi `87.5%->100%` | `452108c` / `sprint4_ocr_eval_report.json` |
| **Sprint 5** | Synthetic KB, hybrid BM25+TF-IDF RAG, domain/ACL isolation, OWASP LLM01 & PII guards, citations, ADR-003 | **VERIFIED** | `27/27` pytest; `1.0` Recall@1/3/MRR, `1.0` Citation/Groundedness, `0` leaks (`7.18 ms`) | `2a8d3ae` / `sprint5_rag_eval_report.json` |
| **Sprint 6** | MCP read-only tool gateway (6 tools, `403` write block), bounded single-agent loop, retry & degradation, ADR-004 | **VERIFIED** | `37/37` pytest; `1.0` task/tool/unsafe-block/recovery (`7.99 ms`) | `096a6fb` / `sprint6_agent_eval_report.json` |
| **Sprint 7** | Supervisor-Specialist multi-agent PII isolation, failure containment, 3-way comparison, Swimlane, ADR-005 | **VERIFIED** | `44/44` pytest; 3-way empirical comparison (`100%` cross-agent PII isolation, `9.17 ms`) | `a7e6391` / `sprint7_3way_eval_report.json` |
| **Sprint 8** | `X-Trace-Id` correlation, prompt registry, metrics/cost-cap/drift ops API, CI regression gate, Docker, ADR-006 | **VERIFIED** | `50/50` pytest; **`15/15` CI regression gates (`ALL_GATES_PASSED`)** | Sprint 8 commit / `sprint8_regression_gate_report.json` |

## Honest Production-Readiness Boundary
- **Implemented & Verified Locally:** Upload hardening, local bilingual OCR, hybrid ACL RAG, MCP read-only gateway, bounded single/multi-agent orchestration, trace correlation, drift/cost telemetry, and automated CI regression gating.
- **Not Implemented (Blocking Before Real-World Pilot/Production):** `AUTH-01` (OIDC/RBAC), `NET-01` (TLS/WAF/rate limits), `DATA-01` (managed DB + WORM audit), `SEC-AV-01` (AV/CDR upload scan), `PRIV-01` (DPDP Act DPIA & retention automation).
