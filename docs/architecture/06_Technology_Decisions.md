# 06 — Architecture Decision Records (ADRs)

## ADR-001: Domain-Aware Tesseract PSM & Selective Pillow Preprocessing
- **Status:** Accepted (Sprint 4 Increment 2)
- **Decision:** Keep zero-extra-dependency Pillow preprocessing with empirically tuned domain defaults (`insurance`: `eng`, PSM 6, preprocess=True; `govtech`: `eng+mar`, PSM 4, preprocess=False).
- **Evidence:** Insurance recall rose `50.0%` -> `100.0%` (`2365.5 ms` -> `1440.5 ms`, `-39.1%`). GovTech raw PSM 4 achieved `100.0%` (`8/8`) recall; sharpening degraded Devanagari conjuncts to `87.5%` (`7/8`).
- **Reconsideration Criteria:** Re-evaluate OpenCV/PaddleOCR/Vision-LLM if field recall on skewed real scans drops below 90%.

## ADR-002: Fail-Closed Upload Hardening & Magic-Byte Provenance Logging
- **Status:** Accepted (Sprint 4 Increment 2)
- **Decision:** Enforce 10 MB streaming cap (`413`), allowlisted magic-byte checks (`PDF`/`JPEG`/`PNG`/`WEBP`/`TXT`), 20 MP Pillow pixel cap, 15s OCR timeout, fail-closed `mar` language-pack check, and log `file_sha256` + `extension_mismatch` in `audit_events`.
