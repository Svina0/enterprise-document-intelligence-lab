# 06 — Architecture Decision Records (ADRs)

## ADR-001: Domain-Aware Tesseract PSM & Selective Pillow Preprocessing
- **Status:** Accepted (Sprint 4 Increment 2)
- **Decision:** Keep zero-extra-dependency Pillow preprocessing with empirically tuned domain defaults (`insurance`: `eng`, PSM 6, preprocess=True; `govtech`: `eng+mar`, PSM 4, preprocess=False).
- **Evidence:** Insurance recall rose `50.0%` -> `100.0%` (`2365.5 ms` -> `1440.5 ms`, `-39.1%`). GovTech raw PSM 4 achieved `100.0%` (`8/8`) recall; sharpening degraded Devanagari conjuncts to `87.5%` (`7/8`).
- **Reconsideration Criteria:** Re-evaluate OpenCV/PaddleOCR/Vision-LLM if field recall on skewed real scans drops below 90%.

## ADR-002: Fail-Closed Upload Hardening & Magic-Byte Provenance Logging
- **Status:** Accepted (Sprint 4 Increment 2)
- **Decision:** Enforce 10 MB streaming cap (`413`), allowlisted magic-byte checks (`PDF`/`JPEG`/`PNG`/`WEBP`/`TXT`), 20 MP Pillow pixel cap, 15s OCR timeout, fail-closed `mar` language-pack check, and log `file_sha256` + `extension_mismatch` in `audit_events`.
## ADR-003: Offline Hybrid Retrieval (BM25 + Word/Char-3gram TF-IDF) Over Heavyweight Vector DB
- **Status:** Accepted (Sprint 5)
- **Context:** Sprint 5 requires reproducible local retrieval across English Insurance and Marathi GovTech policy clauses with strict ACL isolation and zero cloud cost.
- **Options Considered:**
  1. Dense embeddings + Chroma/FAISS (>1 GB local dependencies, non-deterministic downloads).
  2. Pure lexical keyword matching (misses Marathi morphological variants).
  3. Pure-Python hybrid BM25 + sublinear word & char-3gram TF-IDF cosine reranking with pre-scoring domain/ACL filtering.
- **Decision:** Option 3 for local synthetic lab baseline.
- **Measured Evidence:** `1.0` Recall@1, `1.0` Recall@3, `1.0` MRR, `0` ACL leaks, `7.18 ms` mean latency, `$0.00` cost across 10 dual-domain synthetic cases.
- **Reconsideration Criteria:** Migrate to AlloyDB/pgvector + multilingual dense embeddings + cross-encoder reranker when corpus exceeds ~10,000 chunks or requires semantic paraphrase retrieval across long policy booklets.
## ADR-004: In-Process MCP-Compliant Read-Only Gateway & Bounded State-Machine Agent
- **Status:** Accepted (Sprint 6)
- **Context:** Sprint 6 requires tool-calling orchestration with strict least-privilege authorization, step/timeout stop guarantees, failure recovery, and auditability.
- **Options Considered:**
  1. Heavy external agent frameworks (LangChain/CrewAI) with implicit loops and opaque retries.
  2. Direct unguarded Python function calls inside route handlers.
  3. Explicit MCP descriptor registry (`readOnlyHint=True`, `destructiveHint=False`) + bounded deterministic single-agent loop with server-side `ToolAuthorizationError` (`403`) enforcement.
- **Decision:** Option 3 for deterministic governance and clean portability to Google ADK / MCP Toolbox.
- **Measured Evidence:** `37/37` tests pass (`3.79s`); `1.0` task success, `1.0` tool correctness, `1.0` unsafe-action block rate, `1.0` transient failure recovery, `7.99 ms` mean latency, `$0.00` cost.
- **Reconsideration Criteria:** Promote to out-of-process MCP Server (stdio/Streamable HTTP) with OAuth2/mTLS when integrating external enterprise systems (CRM, Policy Admin, Revenue APIs).
## ADR-005: Conditional Multi-Agent Adoption Based on 3-Way Empirical Comparison
- **Status:** Accepted (Sprint 7)
- **Context:** Multi-agent orchestration adds handoff overhead, coordination failure modes, and debugging complexity; it must be justified empirically rather than adopted by default.
- **Options Considered:**
  1. Deterministic rules only (`1.08 ms`).
  2. Controlled Single-Agent + MCP (`8.82 ms`, `0` handoffs).
  3. Supervisor + 3 Specialists with PII-isolated handoff envelopes (`9.17 ms`, `3` handoffs).
- **Decision:** Keep **Controlled Single-Agent + MCP** as the default governed AI workflow; deploy **Multi-Agent** only when strict cross-agent PII isolation or independent compliance/risk sign-off boundaries are required.
- **Measured Evidence:** On 6 dual-domain + adversarial cases (`docs/testing/sprint7_3way_eval_report.json`), Deterministic scored `66.7%` routing (`0%` attack catch); Single-Agent scored `100%` routing & attack catch (`8.82 ms`); Multi-Agent matched accuracy (`9.17 ms`) and achieved `100%` cross-agent PII isolation (`policy_agent_received_raw_text=False`) with verified specialist failure containment (`failed_agent` attribution).
- **Reconsideration Criteria:** Re-benchmark token cost and latency deltas if live LLM reasoning calls are attached to each specialist hop (where 3 hops multiply LLM latency and token cost ~3x).
## ADR-006: Lightweight SQLite Telemetry, Versioned Prompt Manifest & Unified CI Regression Gate
- **Status:** Accepted (Sprint 8)
- **Context:** Pilot readiness requires request trace correlation, prompt/model versioning, latency/cost/drift visibility, and automated release gates without requiring heavy external APM infrastructure locally.
- **Options Considered:**
  1. Manual ad-hoc pytest execution without evaluation thresholds or telemetry.
  2. Self-hosted OpenTelemetry Collector + Prometheus + Grafana stack locally.
  3. Built-in `X-Trace-Id` middleware + SQLite `telemetry_events` + JSON prompt registry + single-command `run_regression_gate.py` enforced via GitHub Actions.
- **Decision:** Option 3 for zero-friction reproducibility and clean future migration to OpenTelemetry + managed Postgres/AlloyDB in pilot deployment.
- **Measured Evidence:** `50/50` tests pass; `15/15` automated gates pass (`docs/testing/sprint8_regression_gate_report.json`); deterministic SQLite handle closing eliminates Windows file-lock races.
- **Reconsideration Criteria:** Export traces/metrics via OpenTelemetry SDK (`OTLP`) to Cloud Trace / Datadog / Prometheus before multi-instance pilot rollout.
