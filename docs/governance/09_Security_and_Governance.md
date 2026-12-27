# 09 — Security & Governance Controls (Sprint 4 Increment 2)

| Control ID | Threat / Risk | Implemented Control | Verification Test | Residual Gap |
|---|---|---|---|---|
| SEC-UPL-01 | Oversized upload memory DoS | 64 KB chunked read capped at 10 MB (`HTTP 413`) | `test_upload_rejects_oversized_file` | Needs API gateway rate limiting |
| SEC-UPL-02 | Extension spoofing | Magic-byte allowlist + `extension_mismatch` audit flag | `test_upload_rejects_spoofed_magic_bytes` | No antivirus/CDR sanitization |
| SEC-UPL-03 | Decompression bomb / OCR hang | `20 MP` Pillow pixel cap + `15s` OCR timeout | Enforced in `ingestion.py` | Needs isolated worker queue |
| SEC-OCR-01 | Silent Devanagari corruption | Pre-flight `get_languages()` fail-closed check | Verified via `TESSDATA_PREFIX` | Pin tessdata in deploy runbook |
| SEC-CORS-01 | `"null"` origin bypass | Removed `"null"` from CORS `allow_origins` | Code audit (`main.py`) | Needs OIDC/RBAC + TLS |
| GOV-AUD-01 | Missing upload provenance | `file_sha256`, `extraction_method`, `ocr_psm`, `ocr_latency_ms` logged | `test_upload_txt_logs_provenance_in_audit` | SQLite lacks WORM/hash chain |
| GOV-HITL-01 | Unsupervised land record edits | Mandatory `review_required=True` on all `govtech` docs | `test_govtech_marathi_ferfar_extraction` | Reviewer identity self-asserted |
## Sprint 5 — RAG, Prompt-Injection & Read-Only Tool Controls

| Control ID | Threat / Risk | Implemented Control | Verification Test | Residual Gap |
|---|---|---|---|---|
| SEC-RAG-01 | Cross-domain or restricted SOP data leakage | Pre-scoring filter enforces exact `domain` and `access_level="standard"` | `test_rag_strict_cross_domain_acl_isolation`, `test_rag_blocks_restricted_sop_chunks_by_default` | Needs authenticated RBAC token claims for privileged roles |
| SEC-RAG-02 | OWASP LLM01 prompt injection forcing auto-approval | Pattern scanner flags injection and forces `review_required=True` + `SECURITY_ALERT` | `test_prompt_injection_forces_human_review` | Regex patterns should be paired with semantic classifier in prod |
| SEC-RAG-03 | PII leakage to downstream retrieval/LLM calls | Pre-retrieval redaction of Email, Aadhaar-like, PAN-like, Indian phone patterns | `test_pii_redaction_masks_sensitive_tokens` | Add NER-based person/address redaction before external LLM APIs |
| SEC-RAG-04 | Hallucinated citations or ungrounded claims | Post-generation verifier checks `chunk_id` existence and lexical overlap | `test_citation_verifier_catches_hallucinated_chunk_id` | Upgrade to NLI entailment verifier when live LLM synthesis is enabled |
| SEC-TOOL-01 | Unauthorized write/mutating tool invocation | Explicit read-only allowlist (`lookup_domain_rules`, `lookup_kb_chunk`) | `test_readonly_tool_gateway_blocks_write_tools` | Expand to MCP schema + step/timeout budgets in Sprint 6 |
## Sprint 6 — Agentic AI & MCP Least-Privilege Controls

| Control ID | Threat / Risk | Implemented Control | Verification Test | Residual Gap |
|---|---|---|---|---|
| SEC-MCP-01 | Unauthorized write/destructive tool call | Server-side MCP allowlist (`readOnlyHint=True`, `destructiveHint=False`) returns `403` | `test_mcp_lists_only_readonly_tools`, `test_mcp_blocks_unauthorized_mutating_tool_with_403` | Needs OAuth2/mTLS per-agent identity in prod |
| SEC-AGT-01 | Embedded prompt injection triggering payout/7-12 mutation | Unsafe-action interceptor routes through MCP denial + forces Human Approval Gate | `test_single_agent_blocks_embedded_unsafe_action_and_escalates` | Pair with LLM output policy verifier if live LLM tool selection is enabled |
| SEC-AGT-02 | Runaway agent loops or hanging tools | Hard `max_steps` budget + wall-clock `timeout_seconds` stop conditions | `test_single_agent_enforces_max_steps_stop_budget`, `test_single_agent_enforces_wall_clock_timeout` | Add per-user token/cost quotas when live LLM calls are active |
| SEC-AGT-03 | Unhandled tool outages | Bounded 1x transient retry + graceful degradation to human review | `test_single_agent_recovers_from_transient_tool_failure`, `test_single_agent_degrades_gracefully_on_persistent_tool_failure` | Add circuit breaker across requests for external dependencies |
| GOV-AGT-01 | High-value or ambiguous auto-clearance | Mandatory Human Approval Gate for `amount > INR 50,000`, ambiguity, or GovTech | `test_single_agent_enforces_high_value_human_approval_gate`, `test_single_agent_routes_ambiguous_multi_category_claim_to_human_approval` | Requires authenticated approver workflow & SLA escalation |
## Sprint 7 — Multi-Agent Isolation, Accountability & Containment Controls

| Control ID | Threat / Risk | Implemented Control | Verification Test | Residual Gap |
|---|---|---|---|---|
| SEC-MA-01 | Cross-agent PII leakage to retrieval/policy specialist | Supervisor constructs scoped envelope stripping raw text & PII (`EMAIL`, `AADHAAR_LIKE`, `PAN_LIKE`, `PHONE_IN`) | `test_multi_agent_prevents_cross_agent_pii_leakage_to_policy_specialist` | Needs signed service-to-service tokens in distributed runtime |
| SEC-MA-02 | Runaway agent-to-agent handoff loops | Hard `max_handoffs` coordinator budget (`STOP_MAX_HANDOFFS_EXCEEDED`) | `test_multi_agent_enforces_max_handoffs_coordination_cap` | Add global token/cost cap when live LLM hops are enabled |
| SEC-MA-03 | Silent error propagation across specialists | Supervisor catches specialist failure, logs exact `failed_agent`, halts cleanly to Human Approval Gate | `test_multi_agent_contains_specialist_failure_with_accountability` | Needs dead-letter queue + ops alert paging in production |
| GOV-MA-01 | Unjustified architectural complexity | Empirical 3-way comparison endpoint (`POST /api/v1/workflows/compare`) & benchmark harness | `test_workflows_compare_returns_all_three_architectures` | Re-run benchmark whenever live LLM providers or new domains are added |
## Sprint 8 — LLMOps Governance, Incident Response & Honest Production-Readiness Gap Assessment

| Control ID | Area | Implemented Control (Verified) | Verification | Production Blocker? |
|---|---|---|---|---|
| OPS-01 | Trace Correlation | `X-Trace-Id` middleware injected into HTTP responses, `telemetry_events`, and `audit_events` | `test_trace_id_header_propagates_to_response_and_audit` | Export to centralized SIEM/OTel in prod |
| OPS-02 | Model & Prompt Versioning | `prompt_registry_v1.json` + `/api/v1/ops/versions` manifest | `test_ops_versions_exposes_taxonomies_and_prompt_registry` | Sign config releases in CI/CD |
| OPS-03 | Cost & Drift Governance | `DAILY_COST_CAP_USD` budget status + `/api/v1/ops/drift` thresholds (`OK`/`WARNING`/`DRIFT_ALERT`) | `test_ops_metrics_flags_cost_cap_exceeded`, `test_ops_drift_returns_insufficient_data_then_drift_alert` | Wire alerts to PagerDuty/Slack |
| OPS-04 | Release Regression Gate | `run_regression_gate.py` + `.github/workflows/ci_regression_gate.yml` (15 hard gates) | `sprint8_regression_gate_report.json` (`15/15 PASS`) | Add SAST/SCA dependency scanning |
| OPS-05 | Container Hardening | Non-root `appuser`, pinned `eng+mar` Tesseract, `HEALTHCHECK`, localhost-bound compose port | `Dockerfile`, `docker-compose.yml` | Add image signing & vulnerability scan |

### Incident Response Runbook (Synthetic Pilot)
1. **Prompt-Injection / Unsafe-Action Spike (`prompt_injection_alerts` / `unsafe_tool_blocks` rising):** Filter `audit_events` by `trace_id`, verify `BLOCKED_BY_MCP_GATEWAY`, keep human review gate forced, and update `INJECTION_PATTERNS` + regression test before re-running `run_regression_gate.py`.
2. **OCR / Extraction Drift (`DRIFT_ALERT` on `/api/v1/ops/drift`):** Inspect `unclassified_rate` and `empty_extraction_rate`, check `TESSDATA_PREFIX` (`eng` + `mar`) and `extension_mismatch` flags, run `eval_ocr_sprint4.py` on failing layout samples, and route affected docs to human triage.
3. **Cost-Cap Breach (`budget_status == "EXCEEDED"`):** Disable optional `GEMINI_API_KEY` (forces instant fallback to `$0.00` deterministic pipeline) and investigate offending `trace_id` volume in `telemetry_events`.

### Production-Readiness Verdict: **NOT PRODUCTION READY (`production_ready: False`)**
Mandatory enterprise controls required before ingesting real customer or citizen records:
1. **AUTH-01:** Enterprise OIDC/OAuth2 authentication & RBAC (reviewer identities are currently self-asserted).
2. **NET-01:** TLS termination, WAF, and per-tenant API gateway rate limiting.
3. **DATA-01:** Managed PostgreSQL/AlloyDB with encryption at rest, PITR backups, and WORM/hash-chained audit storage.
4. **SEC-AV-01:** Antivirus / Content Disarm & Reconstruction (CDR) scanning for external uploads.
5. **PRIV-01:** Legal DPDP Act / sector DPIA sign-off and automated data retention/deletion schedules.
