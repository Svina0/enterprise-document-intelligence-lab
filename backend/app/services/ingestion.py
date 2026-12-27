import hashlib
import os
import shutil
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB enterprise scan cap
MAX_IMAGE_PIXELS = 20_000_000  # 20 MP decompression-bomb guard
OCR_TIMEOUT_SECONDS = 15

# Domain-aware defaults backed by Sprint 4 Inc 2 ablation benchmarks:
# (lang, psm, preprocess) -> Insurance: 100% recall + 39% faster; GovTech: 100% (8/8) Devanagari recall.
DOMAIN_OCR_DEFAULTS: Dict[str, Tuple[str, int, bool]] = {
    "insurance": ("eng", 6, True),
    "govtech": ("eng+mar", 4, False),
}


class UploadTooLargeError(ValueError):
    """Raised when uploaded content exceeds MAX_UPLOAD_BYTES."""


def _configure_tesseract(pytesseract_module: Any) -> None:
    if not shutil.which("tesseract"):
        for candidate in (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ):
            if os.path.exists(candidate):
                pytesseract_module.pytesseract.tesseract_cmd = candidate
                break

    if not os.environ.get("TESSDATA_PREFIX"):
        local_tessdata = Path(os.environ.get("LOCALAPPDATA", "")) / "Tesseract-OCR" / "tessdata"
        if (local_tessdata / "mar.traineddata").exists():
            os.environ["TESSDATA_PREFIX"] = str(local_tessdata)


def _detect_and_validate_magic_bytes(ext: str, content: bytes) -> Tuple[str, bool]:
    if not content:
        raise ValueError("Uploaded file is empty.")

    if ext == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("File content does not match PDF signature.")
        return "pdf", False

    if ext == ".txt":
        if b"\x00" in content:
            raise ValueError("Binary NUL bytes detected in text upload.")
        return "txt", False

    if ext in {".png", ".jpg", ".jpeg"}:
        if content.startswith(b"\xff\xd8\xff"):
            detected = "jpeg"
        elif content.startswith(b"\x89PNG\r\n\x1a\n"):
            detected = "png"
        elif len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            detected = "webp"
        else:
            raise ValueError("File content does not match a valid image signature (JPEG/PNG/WEBP).")
        expected = "jpeg" if ext in {".jpg", ".jpeg"} else "png"
        return detected, (detected != expected)

    raise ValueError(f"Unsupported file type '{ext}'.")


def _preprocess_image(image: Any) -> Tuple[Any, bool]:
    from PIL import Image, ImageFilter, ImageOps

    img = ImageOps.exif_transpose(image).convert("L")
    width, height = img.size
    if max(width, height) < 1800:
        scale = min(2.0, 1800.0 / max(width, height))
        new_w, new_h = max(1, int(width * scale)), max(1, int(height * scale))
        if new_w * new_h <= MAX_IMAGE_PIXELS:
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1).filter(ImageFilter.SHARPEN)
    return img, True


def _ocr_image_bytes(
    image_bytes: bytes,
    lang: str = "eng+mar",
    psm: int = 6,
    preprocess: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    try:
        from PIL import Image, UnidentifiedImageError
        import pytesseract
    except ImportError as exc:
        raise ValueError("OCR libraries are not installed. Run: pip install pytesseract pillow") from exc

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    _configure_tesseract(pytesseract)

    required_langs = [part.strip() for part in lang.split("+") if part.strip()]
    try:
        available = set(pytesseract.get_languages(config=""))
    except Exception:
        raise ValueError("Local Tesseract OCR engine is unavailable on this host.")

    missing = [code for code in required_langs if code not in available]
    if missing:
        raise ValueError(
            f"Required Tesseract language pack(s) missing: {', '.join(missing)}. "
            "Configure TESSDATA_PREFIX to a folder containing the required .traineddata files."
        )

    try:
        with Image.open(BytesIO(image_bytes)) as raw_img:
            width, height = raw_img.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Uploaded image dimensions exceed maximum allowed pixel limit.")
            raw_img.load()
            processed_img, pre_applied = (
                _preprocess_image(raw_img) if preprocess else (raw_img.copy(), False)
            )
    except Image.DecompressionBombError:
        raise ValueError("Uploaded image rejected by decompression-bomb protection.")
    except UnidentifiedImageError:
        raise ValueError("Uploaded image is corrupted or unreadable.")
    except ValueError:
        raise
    except Exception:
        raise ValueError("Uploaded image could not be decoded safely.")

    t0 = time.perf_counter()
    try:
        text = (
            pytesseract.image_to_string(
                processed_img,
                lang=lang,
                config=f"--psm {int(psm)}",
                timeout=OCR_TIMEOUT_SECONDS,
            )
            or ""
        ).strip()
    except RuntimeError:
        raise ValueError(f"Local OCR timed out after {OCR_TIMEOUT_SECONDS}s.")
    except Exception:
        raise ValueError("Local OCR engine failed to process the uploaded image.")

    return text, {
        "ocr_lang": lang,
        "ocr_psm": int(psm),
        "preprocessing_applied": pre_applied,
        "ocr_latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "image_dimensions": f"{width}x{height}",
    }


def extract_document_from_upload(
    filename: str,
    content: bytes,
    domain: str = "insurance",
    psm_override: Optional[int] = None,
    lang_override: Optional[str] = None,
    preprocess: Optional[bool] = None,
) -> Dict[str, Any]:
    if len(content) > MAX_UPLOAD_BYTES:
        raise UploadTooLargeError(
            f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    detected_format, extension_mismatch = _detect_and_validate_magic_bytes(ext, content)
    base_meta: Dict[str, Any] = {
        "file_extension": ext,
        "detected_format": detected_format,
        "extension_mismatch": extension_mismatch,
        "file_size_bytes": len(content),
        "file_sha256": hashlib.sha256(content).hexdigest(),
    }

    if ext == ".txt":
        text = content.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("Uploaded text file is empty.")
        return {
            "text": text,
            "extraction_method": "local_utf8_text",
            "metadata": {**base_meta, "extraction_method": "local_utf8_text"},
        }

    if ext in {".png", ".jpg", ".jpeg"}:
        default_lang, default_psm, default_preproc = DOMAIN_OCR_DEFAULTS.get(
            domain, ("eng+mar", 6, True)
        )
        lang = lang_override or default_lang
        psm = psm_override if psm_override is not None else default_psm
        use_preproc = default_preproc if preprocess is None else preprocess
        text, ocr_meta = _ocr_image_bytes(content, lang=lang, psm=psm, preprocess=use_preproc)
        if not text:
            raise ValueError("No readable text detected in the uploaded image.")
        method = "local_tesseract_ocr_preprocessed" if use_preproc else "local_tesseract_ocr_raw"
        return {
            "text": text,
            "extraction_method": method,
            "metadata": {**base_meta, "extraction_method": method, **ocr_meta},
        }

    t0 = time.perf_counter()
    try:
        reader = PdfReader(BytesIO(content))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception:
        raise ValueError("Uploaded PDF is corrupted or cannot be parsed.")
    text = "\n".join(p for p in pages if p).strip()
    if text:
        return {
            "text": text,
            "extraction_method": "local_pypdf",
            "metadata": {
                **base_meta,
                "extraction_method": "local_pypdf",
                "page_count": len(reader.pages),
                "extraction_latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            },
        }

    raise ValueError(
        "No embedded text found in PDF. Upload a scanned page image (.png/.jpg) for local OCR."
    )


def extract_text_from_upload(filename: str, content: bytes, domain: str = "insurance") -> Tuple[str, str]:
    result = extract_document_from_upload(filename=filename, content=content, domain=domain)
    return result["text"], result["extraction_method"]
