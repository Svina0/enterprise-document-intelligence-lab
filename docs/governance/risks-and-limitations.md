# Risks, Limitations & Responsible AI Governance (v1.0)

## 1. Current Limitations (Verified v1.0 Scope)
- **Not an AI model:** Classification relies purely on deterministic keyword precedence (`claim` > `policy` > `medical`/`hospital` > `Unknown`).
- **Synthetic data only:** Contains 15 fictional records. No real client, personal, or confidential information is permitted.
- **No persistence or audit trail:** State lives in browser memory; refreshing the page resets any manual additions.
- **No authentication or backend security layer:** Static GitHub Pages hosting is intended strictly for demonstration.

## 2. Key Risks & Mitigations
| Risk | Impact | Mitigation in v1.0 | Planned Mitigation (Future Milestones) |
|---|---|---|---|
| **Keyword collision / false positive** (e.g., a policy doc mentioning the word "claim") | Misrouting | Explicit precedence documented in UI and README; Unknown items flagged for review | Hybrid LLM/classifier with confidence thresholds and human override |
| **Over-reliance on automated triage** | Erroneous operational decisions | Responsible AI disclaimer banner; system never approves or rejects claims | Mandatory human-in-the-loop sign-off with immutable audit logging |
| **Users entering confidential data** | Data privacy exposure | Prominent warning in UI and README prohibiting real/client data | On-premises/air-gapped or secured cloud deployment with RBAC |
| **Untrusted text injection (XSS)** | Browser security vulnerability | Safe DOM rendering using `textContent` instead of `innerHTML` | Strict input validation and API schema enforcement in FastAPI |
