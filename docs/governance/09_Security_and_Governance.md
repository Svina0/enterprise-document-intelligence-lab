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
