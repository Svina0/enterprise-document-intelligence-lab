# 08 — Testing & Evaluation Guide (Sprints 1–8)

## Automated Test Suites (`50/50` Passing)
| Test Module | Tests | Coverage Scope |
|---|---:|---|
| `backend/tests/test_api.py` | 10 | Health, taxonomies, deterministic process/review/audit, AUDIT-001, EXTRACT-001, AI fallback |
| `backend/tests/test_ocr_security.py` | 8 | Magic-byte spoofing, PNG-as-JPG audit mismatch, 10 MB `413`, invalid domain/ext, Marathi noisy OCR, E2E PNG OCR |
| `backend/tests/test_rag_governance.py` | 9 | Hybrid retrieval EN/Marathi, cross-domain ACL isolation, restricted SOP block, prompt injection, PII redaction, hallucinated citation catch, read-only tool guard |
| `backend/tests/test_agent_mcp.py` | 10 | Read-only MCP registry, `403` write block, high-value & ambiguity gates, embedded attack block, `max_steps`, transient retry, persistent degradation, wall-clock timeout |
| `backend/tests/test_multi_agent.py` | 7 | Supervisor-Specialist handoffs, cross-agent PII isolation, GovTech gate, injection block, `max_handoffs`, specialist failure containment, 3-way compare |
| `backend/tests/test_llmops_sprint8.py` | 6 | `X-Trace-Id` audit correlation, prompt/taxonomy version manifest, metrics/security telemetry, cost-cap breach, drift alert, honest readiness flag |

## Reproducible Evaluation Harnesses & Artifacts
- **Sprint 4 OCR Ablation:** `python backend/scripts/eval_ocr_sprint4.py` -> `docs/testing/sprint4_ocr_eval_report.json`
- **Sprint 5 RAG & Security Eval:** `python backend/scripts/eval_rag_sprint5.py` -> `docs/testing/sprint5_rag_eval_report.json`
- **Sprint 6 Single-Agent & MCP Eval:** `python backend/scripts/eval_agent_sprint6.py` -> `docs/testing/sprint6_agent_eval_report.json`
- **Sprint 7 3-Way Workflow Eval:** `python backend/scripts/eval_multi_agent_sprint7.py` -> `docs/testing/sprint7_3way_eval_report.json`
- **Sprint 8 Unified Release Gate:** `python backend/scripts/run_regression_gate.py` -> `docs/testing/sprint8_regression_gate_report.json` (`15/15` hard gates)
