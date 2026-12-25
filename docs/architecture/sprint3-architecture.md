# Sprint 3 Architecture: AI-Ready & Dual-Mode Integration

## Overview
Sprint 3 extends the dual-domain (Insurance & GovTech) FastAPI backend with:
1. **Static vs. Live API separation:** GitHub Pages serves `index.html` (zero-backend demo) while `api-demo.html` connects locally to FastAPI (`http://127.0.0.1:8000`).
2. **Pluggable AI Adapter (`backend/app/services/ai_adapter.py`):** Defines a provider-agnostic interface returning structured fields, qualitative uncertainty indicators (no fabricated percentages), evidence references, and model versions.
3. **Explicit Fallback:** When no LLM API key is configured, `UnavailableAIAdapter` triggers the deterministic rule baseline and labels `result_source = "deterministic_rule_baseline_fallback"`.

## Security Boundaries
- Review mutation endpoints (`POST /api/v1/reviews/{review_id}/decision`) are intended for **local execution only** until authentication and RBAC are added.
- Official GovTech land records (7/12, Ferfar) are never auto-modified; human review is mandatory.
- Synthetic data only.
