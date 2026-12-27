# 07 — Implementation & Operations Guide (Sprints 1–8)

## 1. Local Windows Setup (Verified on Python 3.12.3 & Tesseract v5.5.6)
```cmd
cd /d C:\Users\Acer\enterprise-document-intelligence-lab
pip install -r backend\requirements.txt
set "PATH=%PATH%;C:\Program Files\Tesseract-OCR"
set "TESSDATA_PREFIX=%LOCALAPPDATA%\Tesseract-OCR\tessdata"
```
*Note: Ensure `eng.traineddata`, `osd.traineddata`, and `mar.traineddata` exist inside `TESSDATA_PREFIX`. The API fails closed if required language packs are missing.*

## 2. Run API Locally
```cmd
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

## 3. Run Containerized (Docker)
```cmd
docker compose up --build
```

## 4. Core API Endpoints (v8.0.0)
| Capability | Endpoint | Key Governance / Control |
|---|---|---|
| Health & Ops | `GET /health`, `GET /api/v1/ops/{versions,metrics,drift,readiness}` | `X-Trace-Id`, cost cap, drift & honest readiness |
| Deterministic Intake | `POST /api/v1/documents/{classify,extract,process,analyze}` | Duplicate ID guard (`409`), mandatory GovTech review |
| Hardened Upload + OCR | `POST /api/v1/documents/upload` | 10 MB cap (`413`), magic bytes, 20 MP cap, 15s timeout, domain PSM |
| Hybrid RAG + Citations | `POST /api/v1/rag/retrieve`, `POST /api/v1/documents/analyze-grounded` | Domain/ACL isolation, OWASP LLM01 scan, PII redaction, citation check |
| MCP & Single-Agent | `GET /api/v1/mcp/tools`, `POST /api/v1/mcp/call`, `POST /api/v1/agent/investigate` | Read-only allowlist (`403` on writes), `max_steps`, timeout, retry |
| Multi-Agent & Compare | `POST /api/v1/multi-agent/investigate`, `POST /api/v1/workflows/compare` | PII-stripped specialist envelopes, `max_handoffs`, failure containment |
| Human Review & Audit | `GET /api/v1/reviews`, `POST /api/v1/reviews/{id}/decision`, `GET /api/v1/audit/{doc_id}` | Single-finalization guard (`409`), `rule_version` & `trace_id` preserved |

## 5. Run Full Automated Regression & Governance Gate
```cmd
python backend\scripts\run_regression_gate.py
```
