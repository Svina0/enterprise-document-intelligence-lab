# 13 — Applied Research Notes (Measured Lab Baselines vs. Improvements)

> **Scope Notice:** All measurements below are verified on local synthetic Insurance and Maharashtra GovTech datasets. They represent reproducible Proof-of-Value evidence, not real-world production claims.

## Experiment 1 (Sprint 4 Inc 2): Domain-Aware OCR & Preprocessing Ablation
- **Question:** Does uniform image sharpening + default PSM 3 improve bilingual English/Marathi table OCR?
- **Result:** No. On `claim_form.jpg`, switching from default PSM 3 to preprocessed PSM 6 lifted recall from `50.0%` (`3/6`, `2365.5 ms`) to `100.0%` (`6/6`, `1440.5 ms`, `-39.1%` latency). On Marathi `ferfar_record.jpg`, raw PSM 4 achieved `100.0%` (`8/8`, `3486.7 ms`), whereas sharpening degraded Devanagari `क्षेत्र` to `87.5%` (`7/8`).
- **Takeaway:** Preprocessing must be script- and domain-aware; sharpening helps Latin forms but can fracture Devanagari *shirorekha* conjuncts.

## Experiment 2 (Sprint 5): Offline Hybrid RAG & Retrieval Governance
- **Result:** BM25 + word/char-3gram TF-IDF with pre-scoring domain/ACL filtering achieved `1.0` Recall@1/Recall@3/MRR, `1.0` Groundedness & Citation Accuracy, `100%` prompt-injection detection, and `0` cross-domain/restricted SOP leaks at `7.18 ms` mean latency (`$0.00`).

## Experiment 3 (Sprint 6 & 7): Deterministic vs. Single-Agent vs. Multi-Agent
- **Result (`docs/testing/sprint7_3way_eval_report.json`):**
  - Deterministic: `66.7%` routing accuracy, `0%` attack catch, `1.08 ms` latency.
  - Single-Agent + MCP: `100.0%` routing accuracy, `100%` attack catch, `2.0` citations/doc, `8.82 ms` latency, `0` handoffs.
  - Multi-Agent (Supervisor + 3 Specialists): `100.0%` routing accuracy, `100%` attack catch, `100%` cross-agent PII isolation, `9.17 ms` latency, `3` handoffs.
- **Takeaway:** Under deterministic orchestration, multi-agent overhead is tiny (`+0.35 ms`), but its primary governance value is **cross-agent data isolation and specialist failure accountability**, not raw routing accuracy. Under live LLM calls, 3 hops will amplify latency and cost, making Single-Agent + MCP the default recommendation unless isolation is mandated.
