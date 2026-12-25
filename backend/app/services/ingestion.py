from io import BytesIO
from pathlib import Path
from typing import Tuple

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".png", ".jpg", ".jpeg"}


def _ocr_image_bytes(image_bytes: bytes, lang: str = "eng+mar") -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise ValueError(
            "OCR libraries are not installed. Run: pip install pytesseract pillow"
        ) from exc

    try:
        image = Image.open(BytesIO(image_bytes))
        return (pytesseract.image_to_string(image, lang=lang) or "").strip()
    except Exception as exc:
        raise ValueError(
            f"Local OCR failed ({exc}). Ensure Tesseract OCR and the 'mar' language pack are installed."
        ) from exc


def extract_text_from_upload(filename: str, content: bytes) -> Tuple[str, str]:
    """
    Extract UTF-8 text locally from uploaded files.
    Returns (extracted_text, extraction_method).
    """
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    if ext == ".txt":
        text = content.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("Uploaded text file is empty.")
        return text, "local_utf8_text"

    if ext in {".png", ".jpg", ".jpeg"}:
        text = _ocr_image_bytes(content)
        if not text:
            raise ValueError("No readable text detected in the uploaded image.")
        return text, "local_tesseract_ocr"

    # Digital PDF text extraction via pypdf
    reader = PdfReader(BytesIO(content))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n".join(p for p in pages if p).strip()
    if text:
        return text, "local_pypdf"

    raise ValueError(
        "No embedded text found in PDF. Upload a scanned page image (.png/.jpg) for local OCR, "
        "or convert PDF pages to images."
    )