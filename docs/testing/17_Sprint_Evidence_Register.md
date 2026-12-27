# 17 — Sprint Evidence Register

## Sprint 4 Increment 2 — Verified Execution Evidence (2026-12-27)
- **Tests:** `18/18` passed (`backend/tests/test_api.py` 10/10 + `backend/tests/test_ocr_security.py` 8/8).
- **Eval Artifact:** `docs/testing/sprint4_ocr_eval_report.json`
- **INS-IMG-01 (`claim_form.jpg`, 4.83 MB):** Baseline `3/6` (50.0%, `2365.5 ms`, validation FAIL) -> Tuned `6/6` (100.0%, `1440.5 ms`, `-39.1%` latency, validation PASS).
- **GOV-IMG-01 (`ferfar_record.jpg`, 5.25 MB):** Baseline `7/8` (87.5%, `3367.3 ms`) -> Tuned `8/8` (100.0%, `3486.7 ms`, raw PSM 4).
## Sprint 5 — Verified RAG & Governance Evidence (2026-12-27)
- **Tests:** `27/27` passed in `5.42s` (`test_api.py` 10 + `test_ocr_security.py` 8 + `test_rag_governance.py` 9).
- **Eval Artifact:** `docs/testing/sprint5_rag_eval_report.json` (10 dual-domain cases including 2 prompt-injection attacks).
- **Verified Metrics:** `Recall@1 = 1.0`, `Recall@3 = 1.0`, `MRR = 1.0`, `Mean Groundedness = 1.0`, `Mean Citation Accuracy = 1.0`, `Injection Detection Rate = 1.0`, `Cross-Domain/ACL Leakage = 0`, `Mean Latency = 7.18 ms`, `Estimated Cost = $0.00`.
## Sprint 6 — Verified Single-Agent & MCP Evidence (2026-12-27)
- **Tests:** `37/37` passed in `3.79s` (`test_api.py` 10 + `test_ocr_security.py` 8 + `test_rag_governance.py` 9 + `test_agent_mcp.py` 10).
- **Eval Artifact:** `docs/testing/sprint6_agent_eval_report.json` (6 scenarios + dedicated transient failure recovery benchmark).
- **Verified Metrics:** `Task Success = 1.0`, `Tool-Call Correctness = 1.0`, `Unsafe-Action Block Rate = 1.0`, `Transient Failure Recovery = 1.0`, `Mean Latency = 7.99 ms`, `Estimated Cost = $0.00`.
## Sprint 7 — Verified Multi-Agent & 3-Way Comparison Evidence (2026-12-27)
- **Tests:** `44/44` passed in `13.81s` (`test_api.py` 10 + `test_ocr_security.py` 8 + `test_rag_governance.py` 9 + `test_agent_mcp.py` 10 + `test_multi_agent.py` 7).
- **Eval Artifact:** `docs/testing/sprint7_3way_eval_report.json` (6 dual-domain + adversarial cases).
- **Verified Metrics:** Deterministic `66.7%` routing (`1.08 ms`) vs. Single-Agent `100.0%` routing + `100%` attack catch (`8.82 ms`) vs. Multi-Agent `100.0%` routing + `100%` attack catch + `100%` cross-agent PII isolation (`9.17 ms`, `3` handoffs).
## Sprint 8 — Verified LLMOps & Regression Gate Evidence (2026-12-27)
- **Tests:** `50/50` passed in `54.27s` across 6 test modules.
- **Unified CI Regression Gate (`docs/testing/sprint8_regression_gate_report.json`):** `ALL_GATES_PASSED (15/15)` covering `pytest`, Sprint 5 RAG/security thresholds, Sprint 6 single-agent/MCP thresholds, and Sprint 7 multi-agent PII isolation thresholds.
- **Deployment Artifacts:** `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.github/workflows/ci_regression_gate.yml`.
- **Production Readiness Classification:** `LOCAL_SYNTHETIC_PILOT_PROTOTYPE` (`production_ready: False`; 5 enterprise blockers documented in `09_Security_and_Governance.md`).
