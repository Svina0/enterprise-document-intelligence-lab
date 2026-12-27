# 17 — Sprint Evidence Register

## Sprint 4 Increment 2 — Verified Execution Evidence (2026-12-27)
- **Tests:** `18/18` passed (`backend/tests/test_api.py` 10/10 + `backend/tests/test_ocr_security.py` 8/8).
- **Eval Artifact:** `docs/testing/sprint4_ocr_eval_report.json`
- **INS-IMG-01 (`claim_form.jpg`, 4.83 MB):** Baseline `3/6` (50.0%, `2365.5 ms`, validation FAIL) -> Tuned `6/6` (100.0%, `1440.5 ms`, `-39.1%` latency, validation PASS).
- **GOV-IMG-01 (`ferfar_record.jpg`, 5.25 MB):** Baseline `7/8` (87.5%, `3367.3 ms`) -> Tuned `8/8` (100.0%, `3486.7 ms`, raw PSM 4).
