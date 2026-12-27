# Sprint 4: Hardened Upload Security, Bilingual Local OCR (`eng+mar`) & Ablation Evaluation

> **Program:** Enterprise Document Intelligence & Human Review Engine (`Svina0/enterprise-document-intelligence-lab`)
>
> **Classification:** Independent Synthetic-Data Proof of Value (`LOCAL_SYNTHETIC_PILOT_PROTOTYPE`, `production_ready=False`)
>
> **Evidence Scope for This Document:** Verified directly against uploaded `backend/app/services/ingestion.py`, `backend/scripts/eval_ocr_sprint4.py`, `backend/tests/test_ocr_security.py`, `backend/app/main.py`, `backend/app/services/extraction.py`, `backend/requirements.txt`, `README.md`, and `PROJECT_STATUS.md` (Sprint 4 Inc 1 `ab8a34e` & Inc 2 `452108c`).

---

## 1. Sprint Objective

Extend the text-only Sprint 1–3 API into a **hardened, offline-first file ingestion and bilingual OCR engine** capable of reading `.txt`, `.pdf`, `.png`, and `.jpg/.jpeg` uploads across **Insurance FNOL (English)** and **Maharashtra GovTech 7/12 & Ferfar (English + Marathi Devanagari)** without sending a single byte to external cloud OCR or LLM APIs:

1. Enforce multi-layer **upload security** (10 MB streaming cap, extension allowlist, magic-byte inspection, 20 MP decompression-bomb guard, 15s OCR timeout, SHA-256 provenance).
2. Implement **domain-aware local Tesseract OCR** (`DOMAIN_OCR_DEFAULTS`: Insurance `eng` + PSM 6 + preprocessing; GovTech `eng+mar` + PSM 4 + raw image).
3. Harden **bilingual Devanagari regexes** against OCR table pipes, visarga colons, and corrupted labels.
4. Build a **reproducible ablation harness** (`eval_ocr_sprint4.py`) isolating PSM impact vs. preprocessing impact.
5. Lock upload security and end-to-end OCR behavior behind **8 automated tests** in `test_ocr_security.py`.

---

## 2. Business Problem

Real-world Insurance claim desks and Maharashtra Tehsil/Talathi offices do not receive clean JSON—they receive **scanned PDFs, smartphone photos, misnamed files, and noisy Marathi tables**. Adopting naive file uploads or cloud vision APIs creates four enterprise risks:

* **File-Upload Attack Surface:** Accepting files by filename extension alone allows attackers to upload disguised executables (`MZ...` renamed `.jpg`), decompression bombs (tiny compressed PNGs expanding to gigabytes of RAM), or oversized files that crash workers.
* **Cloud Data Egress & Cost:** Sending citizen 7/12 land records or policyholder medical bills to third-party vision APIs triggers DPDP Act / InfoSec blockers and recurring per-page costs.
* **One-Size-Fits-All OCR Failure:** Default Tesseract settings (`PSM 3`, `eng+mar`) struggle on structured English tables and degrade Marathi Devanagari diacritics when aggressive sharpening is applied blindly.
* **Unmeasured "Vibes" Tuning:** Without an ablation harness measuring field-level recall and latency, teams cannot prove whether preprocessing actually helped or hurt.

---

## 3. Core Technical Concepts (10-Point Leadership Breakdown)

### 3.1 Multi-Layer Upload Security & Magic-Byte Validation (`ingestion.py`)

* **What is it?** Inspecting raw file header bytes ("magic bytes") alongside streaming size caps (`MAX_UPLOAD_BYTES = 10 MB`) and extension allowlists (`{.txt, .pdf, .png, .jpg, .jpeg}`) before decoding.
* **Why is it needed?** Filenames and HTTP `Content-Type` headers are caller-controlled and trivially spoofed.
* **How does it work?** `main.py :: api_upload()` reads uploads in 64 KB chunks (`await file.read(65536)`), aborting immediately with `HTTP 413` if `total > MAX_UPLOAD_BYTES`. `ingestion.py :: _detect_and_validate_magic_bytes()` verifies `%PDF-` for PDFs, rejects NUL bytes (`\x00`) in `.txt`, and checks JPEG (`\xff\xd8\xff`), PNG (`\x89PNG\r\n\x1a\n`), or WEBP (`RIFF...WEBP`) signatures—flagging `extension_mismatch=True` when a valid PNG is misnamed `.jpg` while rejecting spoofed executables (`MZ...`) with `HTTP 400`.
* **Where is it used in our project?** `backend/app/main.py :: api_upload()` and `backend/app/services/ingestion.py :: _detect_and_validate_magic_bytes()`.
* **Which library implements it?** Pure Python `bytes` slicing + `FastAPI` `UploadFile` + `hashlib.sha256`.
* **What alternatives exist?** `python-magic` (`libmagic`), ClamAV antivirus, enterprise Content Disarm & Reconstruction (CDR).
* **What are the trade-offs?** Zero OS-library friction across Windows and Linux containers; however, magic-byte inspection is **not** malware scanning—`SEC-AV-01` (AV/CDR) remains a documented production blocker.
* **How is it tested?** Directly verified in `test_ocr_security.py`: `test_upload_rejects_spoofed_magic_bytes`, `test_upload_flags_misnamed_png_as_jpg_in_audit`, `test_upload_rejects_oversized_file` (`413`), and `test_upload_rejects_unsupported_extension` (`400`).
* **What are the security implications?** Blocks polyglot/spoofed executable uploads and memory exhaustion at the API perimeter; logs `file_sha256` and `extension_mismatch` into `audit_events` for forensic traceability.
* **How would I explain it to a client?** *"We never trust a file's label—we inspect its actual binary fingerprint, cap its size while streaming, and log a cryptographic SHA-256 hash into the audit trail before OCR ever touches it."*

### 3.2 Decompression-Bomb & OCR Timeout Protection (`ingestion.py`)

* **What is it?** Bounding decoded image pixel count (`MAX_IMAGE_PIXELS = 20_000_000`) and wall-clock Tesseract execution (`OCR_TIMEOUT_SECONDS = 15`).
* **Why is it needed?** A malicious 50 KB PNG can decompress into a 100-megapixel bitmap that OOM-kills the server; a noisy scan can hang Tesseract indefinitely.
* **How does it work?** `_ocr_image_bytes()` sets `Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS`, explicitly checks `width * height > MAX_IMAGE_PIXELS`, catches `Image.DecompressionBombError`, and passes `timeout=OCR_TIMEOUT_SECONDS` to `pytesseract.image_to_string()` (catching `RuntimeError` → `ValueError` → `HTTP 400`).
* **Where is it used in our project?** `backend/app/services/ingestion.py :: _ocr_image_bytes()`.
* **Which library implements it?** `pillow>=10.0.0` (`PIL.Image`) + `pytesseract>=0.3.13`.
* **What alternatives exist?** Container-level cgroup memory limits, async Celery/Cloud Tasks worker queues with hard kill timers.
* **What are the trade-offs?** Protects synchronous FastAPI workers cleanly in a PoV; in high-traffic production, CPU-bound OCR should move to async background workers so heavy scans never block fast JSON routes.
* **How is it tested?** Verified via `MAX_IMAGE_PIXELS` guard in code and 15s timeout parameter passed to `pytesseract`.
* **What are the security implications?** Mitigates application-layer Denial of Service (CPU/RAM exhaustion) on public upload endpoints.
* **How would I explain it to a client?** *"We enforce strict pixel and time budgets on every scan so a corrupted or maliciously huge image can never freeze the server."*

### 3.3 Domain-Aware Local Tesseract OCR & Page Segmentation Modes (`DOMAIN_OCR_DEFAULTS`)

* **What is it?** Selecting Tesseract language packs (`eng` vs. `eng+mar`), Page Segmentation Modes (`PSM 6` vs. `PSM 4`), and preprocessing dynamically based on the business domain.
* **Why is it needed?** English claim forms and Marathi Ferfar tables have completely different script complexity and layout geometry.
* **How does it work?** `DOMAIN_OCR_DEFAULTS` maps:
  * `"insurance": ("eng", 6, True)` — single-language English (`eng`) avoids Marathi character confusion, `PSM 6` assumes a uniform block of text, and preprocessing (`L` grayscale + Lanczos upscale + autocontrast + sharpen) boosts clean form contrast.
  * `"govtech": ("eng+mar", 4, False)` — bilingual `eng+mar` reads Devanagari + English IDs (`FER-102`), `PSM 4` assumes a single column of variable-size text/rows, and **raw (`preprocess=False`)** avoids sharpening artifacts that break Marathi matras (vowel signs).
  * Fail-closed language check: calls `pytesseract.get_languages()` and raises `ValueError` if `mar.traineddata` is missing.
* **Where is it used in our project?** `backend/app/services/ingestion.py` (`DOMAIN_OCR_DEFAULTS`, `_configure_tesseract`, `_ocr_image_bytes`).
* **Which library implements it?** `pytesseract>=0.3.13` wrapping local Tesseract OCR binary (`v5.5.6` local Windows; Debian `tesseract-ocr-mar` on Hugging Face Spaces).
* **What alternatives exist?** PaddleOCR, EasyOCR, Surya OCR, Google Document AI, Azure AI Document Intelligence, Multimodal LLMs (Gemini Vision).
* **What are the trade-offs?** `$0.00` runtime cost, 100% air-gappable, and zero PII egress; trade-off is higher sensitivity to skew/handwriting and **cross-OS `traineddata` drift** (`8/8` Windows vs. `7/8` Debian cloud).
* **How is it tested?** Verified end-to-end on synthetic PNGs in `test_ocr_security.py :: test_upload_synthetic_png_end_to_end_ocr()` and benchmarked in `eval_ocr_sprint4.py`.
* **What are the security implications?** Fail-closed check prevents silently running English-only OCR on a Marathi land record when `mar.traineddata` is misconfigured.
* **How would I explain it to a client?** *"Instead of paying per page to send citizen documents to an external cloud, we run local bilingual OCR tuned specifically for each domain—and our benchmarks proved that sharpening helps English claims but hurts Marathi script."*

### 3.4 Reproducible OCR Ablation Harness (`eval_ocr_sprint4.py`)

* **What is it?** A repeatable evaluation script that runs identical test images across three controlled configurations—`baseline_raw_psm3`, `improved_preprocessed`, and `ablation_raw_tuned_psm`—measuring field-level recall, classification, validation, and latency.
* **Why is it needed?** Isolates *which change* (PSM tuning vs. image preprocessing) actually caused accuracy or latency improvements.
* **How does it work?** Calls `extract_document_from_upload()` with explicit `psm_override`, `lang_override`, and `preprocess` flags, runs Sprint 2's `classify_document` → `extract_fields` → `validate_document`, normalizes zero-width joiners (`\u200d`), compares against ground-truth `expected_fields`, and writes JSON evidence to `docs/testing/sprint4_ocr_eval_report.json`.
* **Where is it used in our project?** `backend/scripts/eval_ocr_sprint4.py`.
* **Which library implements it?** Pure Python (`time.perf_counter`, `json`, `pathlib`) calling internal services.
* **What alternatives exist?** `jiwer` (CER/WER text-level metrics), MLflow/Weights & Biases experiment tracking.
* **What are the trade-offs?** Business-centric **field recall** (`6/6`, `8/8`) directly measures operational impact rather than raw character error rate; limitation is that `CASES` currently hardcodes local Windows download paths (`C:\Users\Acer\Downloads\...`).
* **How is it tested?** Executed via CLI to generate `docs/testing/sprint4_ocr_eval_report.json`.
* **What are the security implications?** Uses synthetic test images only; never commits real customer/citizen scans.
* **How would I explain it to a client?** *"We don't guess at OCR settings—we run controlled A/B ablations measuring exact field recall and latency so every configuration choice is backed by evidence."*

---

## 4. Simple Explanation (Level 1 — Non-Technical)

Sprint 4 gives our document office **eyes and a security scanner**. Instead of only accepting typed text, the office now accepts uploaded PDFs, photos, and text files. First, a security scanner checks that the file isn't too big, isn't a disguised virus/program, and isn't a corrupted "image bomb." Then, a local offline reader (Tesseract) reads English claims and Marathi land records right on our own machine at `$0` cost—using slightly different reading glasses for English forms vs. Marathi script—and hands the text straight into our Sprint 2 rule and human-review pipeline.

---

## 5. Solution Architect Explanation (Level 2 — PM / Architect)

Sprint 4 implements a **Hardened Ingestion Perimeter** (`POST /api/v1/documents/upload`) that converges cleanly into Sprint 1–2's `_process_document()` spine without duplicating downstream logic. By embedding `ingestion_metadata` (`file_sha256`, `detected_format`, `extension_mismatch`, `ocr_lang`, `ocr_psm`, `ocr_latency_ms`) directly into the `DOCUMENT_PROCESSED` audit payload, the architecture achieves full **binary-to-decision lineage**. Crucially, the ablation harness (`eval_ocr_sprint4.py`) demonstrates empirical engineering discipline: proving that `preprocess=True` improves English Insurance recall/speed while `preprocess=False` preserves Marathi Devanagari fidelity.

---

## 6. Developer Explanation (Level 3 — Engineering)

`main.py :: api_upload()` validates `domain in ALLOWED_DOMAINS`, streams `UploadFile` in 64 KB chunks against `MAX_UPLOAD_BYTES` (`413`), and invokes `ingestion.py :: extract_document_from_upload()`. After extension allowlisting and `_detect_and_validate_magic_bytes()`, `.txt` decodes UTF-8, `.pdf` extracts embedded text via `pypdf.PdfReader`, and images route to `_ocr_image_bytes()`. `_ocr_image_bytes()` enforces `MAX_IMAGE_PIXELS`, verifies required Tesseract language packs via `pytesseract.get_languages()`, optionally runs `_preprocess_image()` (EXIF transpose → grayscale → Lanczos upscale `< 1800px` → autocontrast → sharpen), and executes `pytesseract.image_to_string(..., config=f"--psm {int(psm)}", timeout=15)`. Extracted text and metadata flow directly into `_process_document()`.

---

## 7. Main Architecture (Sprint 4 Hardened Upload & Bilingual OCR)

```mermaid
flowchart LR
    Upload["POST /api/v1/documents/upload<br/>(Multipart Form: file, domain, doc_id)"] --> Guard1["Streaming Cap & Domain Guard<br/>main.py (10 MB -> 413 | Domain -> 400)"]
    Guard1 --> Guard2["Magic-Byte & SHA-256 Inspector<br/>ingestion.py (_detect_and_validate_magic_bytes)"]
    Guard2 -->|"Spoofed / Unsupported"| Err400["HTTP 400 Bad Request"]
    Guard2 -->|".txt"| Txt["UTF-8 Text Decoder"]
    Guard2 -->|".pdf"| Pdf["pypdf.PdfReader<br/>(Embedded Text)"]
    Guard2 -->|".png / .jpg"| ImgGuard["20 MP Bomb Guard + Lang Pack Check<br/>(Fail-Closed mar.traineddata)"]
    ImgGuard --> Router{"DOMAIN_OCR_DEFAULTS"}
    Router -->|"insurance"| InsOCR["eng | PSM 6 | Preprocessed<br/>(Grayscale + Upscale + Sharpen)"]
    Router -->|"govtech"| GovOCR["eng+mar | PSM 4 | Raw Image<br/>(Preserves Devanagari Matras)"]
    InsOCR --> Tess["Local Tesseract OCR<br/>(15s Timeout, $0.00 Egress)"]
    GovOCR --> Tess
    Txt --> Spine["Sprint 2 Spine: _process_document()<br/>Classify -> Extract -> Validate -> Review -> Audit"]
    Pdf --> Spine
    Tess --> Spine
```

---

## 8. Data Flow & Swimlane (`POST /api/v1/documents/upload`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller / Demo UI
    participant M as main.py (api_upload)
    participant I as ingestion.py
    participant T as Local Tesseract (eng+mar)
    participant P as _process_document() + SQLite

    C->>M: POST /api/v1/documents/upload (file + domain + doc_id)
    M->>M: Validate domain & stream 64 KB chunks (<= 10 MB)
    alt > 10 MB
        M-->>C: 413 Payload Too Large
    else Within Cap
        M->>I: extract_document_from_upload(filename, content, domain)
        I->>I: Check extension, magic bytes & compute SHA-256
        alt Spoofed / Invalid Signature
            I-->>M: ValueError -> HTTP 400
            M-->>C: 400 Bad Request
        else Valid Image
            I->>I: Enforce 20 MP limit & verify eng/mar language packs
            I->>T: image_to_string(lang, --psm 6 or 4, timeout=15s)
            T-->>I: Raw OCR text + ocr_latency_ms
            I-->>M: {text, metadata (sha256, extension_mismatch, psm)}
            M->>P: _process_document(DocumentInput, ingestion_metadata)
            P-->>C: 200 OK (ProcessResponse + ingestion_metadata + audit_event_id)
        end
    end
```

---

## 9. Code Structure (Verified Sprint 4 Files)

```text
enterprise-document-intelligence-lab/
├── backend/
│   ├── requirements.txt                # Verified: pypdf>=5.0.0, pillow>=10.0.0, pytesseract>=0.3.13, python-multipart>=0.0.9
│   ├── app/
│   │   ├── main.py                     # Verified: POST /api/v1/documents/upload (64 KB streaming 413 guard)
│   │   └── services/
│   │       ├── ingestion.py            # Verified: Magic bytes, 20 MP guard, DOMAIN_OCR_DEFAULTS, Tesseract timeout
│   │       └── extraction.py           # Verified: Devanagari normalization, GOV_STOP, pipe-tolerant regexes
│   ├── scripts/
│   │   └── eval_ocr_sprint4.py         # Verified: 3-mode ablation harness (PSM 3 vs preprocessed vs raw tuned PSM)
│   └── tests/
│       └── test_ocr_security.py        # Verified: 8 automated upload security & end-to-end OCR tests
└── docs/
    └── testing/
        └── sprint4_ocr_eval_report.json # Reported: Generated output of eval_ocr_sprint4.py
```

---

## 10. Important Files & Functions (Directly Verified)

| File | Symbol | Verified Behavior |
| :--- | :--- | :--- |
| `ingestion.py` | `DOMAIN_OCR_DEFAULTS` | `"insurance": ("eng", 6, True)` and `"govtech": ("eng+mar", 4, False)`. |
| `ingestion.py` | `_detect_and_validate_magic_bytes()` | Validates `%PDF-`, NUL-free `.txt`, JPEG/PNG/WEBP headers; flags `extension_mismatch`. |
| `ingestion.py` | `_preprocess_image()` | EXIF transpose → grayscale → Lanczos upscale (`<1800px`, `<=20MP`) → autocontrast → sharpen. |
| `ingestion.py` | `_ocr_image_bytes()` | Enforces `MAX_IMAGE_PIXELS`, checks `pytesseract.get_languages()`, runs `image_to_string` with `timeout=15`. |
| `ingestion.py` | `extract_document_from_upload()` | Orchestrates size/ext/magic-byte checks, SHA-256 hashing, TXT/PDF/Image routing, and metadata assembly. |
| `main.py` | `api_upload()` | Streams 64 KB chunks (`413` on overflow), calls `extract_document_from_upload()`, funnels into `_process_document()`. |
| `eval_ocr_sprint4.py` | `evaluate_mode()`, `main()` | Benchmarks `baseline_raw_psm3`, `improved_preprocessed`, and `ablation_raw_tuned_psm` on Insurance & Marathi cases. |
| `test_ocr_security.py` | 8 `test_*` functions | Tests spoofed `MZ` payload (`400`), misnamed PNG-as-JPG audit flag, `413` oversize, `.exe` block, invalid domain, SHA-256 audit, noisy Marathi OCR regexes, and live synthetic PNG OCR. |

---

## 11. Libraries & Their Significance (`backend/requirements.txt` — Verified)

| Library & Pin | Sprint 4 Role |
| :--- | :--- |
| `python-multipart>=0.0.9` | Required by FastAPI to parse `multipart/form-data` (`UploadFile` + `Form` fields). |
| `pillow>=10.0.0` (`PIL`) | Image decoding, `MAX_IMAGE_PIXELS` bomb defense, EXIF transpose, grayscale/upscale/sharpen preprocessing, and synthetic PNG generation in tests. |
| `pytesseract>=0.3.13` | Python wrapper invoking the local Tesseract OCR binary (`v5.5.6` Windows / Debian `tesseract-ocr-mar`) with `--psm` and `timeout`. |
| `pypdf>=5.0.0` | Extracts embedded text from digital PDFs locally without OCR overhead. |

---

## 12. Implementation Sequence

1. Add `pypdf`, `pillow`, `pytesseract`, and `python-multipart` to `backend/requirements.txt`.
2. Build `ingestion.py` (Inc 1: basic TXT/PDF/Image extraction; Inc 2: 10 MB cap, magic bytes, 20 MP guard, 15s timeout, fail-closed `mar` language check, `DOMAIN_OCR_DEFAULTS`).
3. Harden `extraction.py` with Devanagari numeral translation, visarga-to-colon repair, pipe-border tolerance, and `MUTATION_ID_FALLBACK_RE`.
4. Wire `POST /api/v1/documents/upload` in `main.py` with 64 KB chunked streaming and `ingestion_metadata` audit logging.
5. Build `eval_ocr_sprint4.py` to benchmark PSM 3 vs. domain-tuned PSM 4/6 and preprocessing.
6. Lock 8 security and E2E OCR assertions in `backend/tests/test_ocr_security.py`.

---

## 13. Integration Points

* **Upstream:** `api-demo.html`, Swagger UI `/docs`, and Hugging Face Space Tab 2 (*Hardened Bilingual OCR Upload*).
* **OS / Container Dependency:** Requires system-level `tesseract` binary plus `eng.traineddata` and `mar.traineddata` (configured via `_configure_tesseract()` on Windows or `packages.txt` on Debian/Hugging Face).
* **Downstream:** Outputs standard `DocumentInput` + `ingestion_metadata` directly into `_process_document()`, triggering Sprint 2 classification, extraction, validation, human review, and audit logging.

---

## 14. Challenges & Root Causes (Verified in Code & Cloud Evidence)

* **Preprocessing Hurt Marathi Devanagari:** Sharpening and autocontrast improved English Insurance claims (`50% → 100%`, `-39.1%` latency) but degraded fine Devanagari matras; ablation proved `"govtech": ("eng+mar", 4, False)` achieved `8/8` (`100%`) locally.
* **Real Cross-OS OCR Drift (Cloud Verification Evidence):** Running the exact same `ferfar_record.jpg` (`5.3 MB`) yielded **`8/8` fields** on local Windows Tesseract `v5.5.6` vs. **`7/8` fields** (`2934.4 ms`, queued `REV-85BE2612`) on Debian `tesseract-ocr-mar` on Hugging Face Spaces—proving that OS-level `traineddata` builds (`tessdata_fast` vs. `tessdata_best`) cause real environment drift.
* **Live Extension Mismatch Caught:** `ferfar_record.jpg` was actually PNG bytes (`detected_format=png`, `extension_mismatch=True`), caught automatically by `_detect_and_validate_magic_bytes()`.
* **Hardcoded Local Paths in Eval Harness (Code Audit Finding):** `eval_ocr_sprint4.py` references `C:\Users\Acer\Downloads\...` for its two sample images, meaning it skips those cases on CI runners or other developer machines unless paths are moved into a repo fixture directory or env var.

---

## 15. Design Decisions & Alternatives

* **Decision 1 — Local Tesseract over Cloud Vision / Multimodal LLM:** Chosen for `$0.00` spend, offline/air-gapped capability, and zero PII egress. *Reconsideration trigger:* Handwritten forms or complex multi-column tables where Tesseract recall drops below acceptable SLA.
* **Decision 2 — Domain-Specific `DOMAIN_OCR_DEFAULTS` over Global Settings:** Backed directly by `eval_ocr_sprint4.py` ablation data rather than guesswork.
* **Decision 3 — Flag `extension_mismatch` Instead of Hard-Blocking Misnamed Valid Images:** Allows legitimate user-renamed PNGs (`ferfar_record.jpg`) to process while recording the anomaly in `audit_events` for security visibility, while still hard-blocking spoofed non-images (`MZ...` → `400`).

---

## 16. Testing & Actual Results

* **Directly Verified in `backend/tests/test_ocr_security.py` (8 Tests):**
  1. `test_upload_rejects_spoofed_magic_bytes` (`MZ...` → `400`)
  2. `test_upload_flags_misnamed_png_as_jpg_in_audit` (`detected_format=="png"`, `extension_mismatch is True`)
  3. `test_upload_rejects_oversized_file` (`>10 MB` → `413`)
  4. `test_upload_rejects_unsupported_extension` (`.exe` → `400`)
  5. `test_upload_rejects_invalid_domain_before_processing` (`400`)
  6. `test_upload_txt_logs_provenance_in_audit` (`64`-char `file_sha256` in audit payload)
  7. `test_extraction_recovers_all_fields_from_noisy_marathi_ocr` (`8/8` Marathi fields from noisy pipe/visarga text)
  8. `test_upload_synthetic_png_end_to_end_ocr` (Live Pillow PNG → Tesseract `PSM 6` → `Claim Form`, `passed=True`)
* **Reported Results (`PROJECT_STATUS.md` & Cloud Sync):**
  * Sprint 4 Inc 2 (`452108c`): `18/18` pytest passing; Insurance `50% → 100%` (`1440.5 ms`, `-39.1%` latency); Local Windows Marathi `87.5% → 100%` (`8/8` raw PSM 4).
  * Live Hugging Face Debian Cloud: `ferfar_record.jpg` extracted `7/8` fields (`2934.4 ms`, `extension_mismatch=True`, queued `REV-85BE2612`).

---

## 17. Security & Governance Controls

* **Verified Controls:** 10 MB streaming cap (`413`), extension allowlist (`400`), magic-byte inspection (`400` on spoofing, audit flag on mismatch), 20 MP decompression-bomb guard, 15s OCR timeout, fail-closed `mar` language-pack check, SHA-256 binary provenance in `audit_events`.
* **Open Production Blockers:** `SEC-AV-01` (no antivirus or CDR malware sanitization on uploads), `NET-01` (TLS/WAF), `AUTH-01` (authenticated uploader identity), `PRIV-01` (public sandbox must never receive real citizen/policyholder scans).

---

## 18. Known Limitations

* **Scanned PDFs Not Auto-Rasterized:** `ingestion.py` extracts embedded text from PDFs via `pypdf` and explicitly raises `ValueError` for image-only scanned PDFs (requiring `.png`/`.jpg` upload instead of `pdf2image`/Poppler rasterization).
* **Cross-OS OCR Drift:** Different OS Tesseract/traineddata packages (`Windows v5.5.6` vs. `Debian tesseract-ocr-mar`) produce different recall (`8/8` vs. `7/8`) unless container binaries and `.traineddata` files are pinned identically.
* **Synchronous CPU Blocking:** OCR runs inline inside `api_upload()` (`1.1s–2.9s`), creating the bimodal `p50` (`24.94 ms`) vs. `p95` (`3109.33 ms`) latency tail observed in Sprint 8.
* **Hardcoded Local Paths in `eval_ocr_sprint4.py`:** Sample image paths point to `C:\Users\Acer\Downloads\...`.

---

## 19. Business Value

* **Zero-Cost Bilingual Document Intake:** Processes English Insurance claims and Marathi 7/12 + Ferfar scans locally at `$0.00` external API spend.
* **Defensible Security Posture:** Proves to CISO teams that file-upload hardening (magic bytes, streaming size caps, pixel limits, SHA-256 audit hashes) is engineered from the start—not an afterthought.
* **Empirical Tuning Culture:** Replaces subjective OCR tweaks with reproducible ablation evidence.

---

## 20. Client Explanation (Executive & Operations)

*"Sprint 4 lets your teams upload real scanned claims and Marathi land records with zero cloud OCR fees and zero data leaving your environment. Every upload passes a strict security perimeter—size caps, binary fingerprint checks, pixel-bomb protection, and SHA-256 audit hashing—before domain-tuned local OCR reads it. When we deployed from Windows to Linux, our own governance caught a 1-field Marathi OCR drift and automatically routed the record to a human officer—proving why fail-safe human review matters."*

---

## 21. Interview Questions (AI Transformation Leader / Architect)

1. **Why did your team turn OFF image preprocessing (`preprocess=False`) for Marathi GovTech documents when it improved English Insurance forms by 50%?** *(Tests data-driven ablation discipline over blind best-practice assumptions.)*
2. **Why inspect magic bytes if you already check `.jpg`/`.png` extensions, and what security gap still remains even after magic-byte validation?** *(Tests defense-in-depth and knowing the boundary between magic-byte checks and `SEC-AV-01` AV/CDR.)*
3. **You observed `8/8` Marathi fields on Windows and `7/8` on Debian Linux for the exact same file. As an AI Leader, how do you prevent cross-OS OCR drift in production?** *(Tests Docker/binary/`traineddata` pinning, CI regression gates, and fail-safe HITL routing.)*

---

## 22. Lessons Learned

* **Ablations Prevent "Helpful" Regressions:** Without `eval_ocr_sprint4.py`, applying grayscale+sharpen globally would have silently degraded Marathi Devanagari accuracy.
* **Real-World Drift Is Your Strongest Proof Point:** Catching real cross-OS OCR drift (`8/8 → 7/8`) and a real `extension_mismatch=True` on live cloud deployment proves why governance and human-in-the-loop review are non-negotiable.

---

## 23. Evidence References

* **Verified Directly:** `backend/app/services/ingestion.py`, `backend/scripts/eval_ocr_sprint4.py`, `backend/tests/test_ocr_security.py`, `backend/app/main.py`, `backend/app/services/extraction.py`, `backend/requirements.txt`, `README.md`, `PROJECT_STATUS.md`.
* **Reported:** Sprint 4 Inc 1 (`ab8a34e`), Sprint 4 Inc 2 (`452108c`, `18/18` pytest), `docs/testing/sprint4_ocr_eval_report.json`, live Hugging Face Space Tab 2 Debian cloud run (`7/8` fields, `2934.4 ms`, `REV-85BE2612`).