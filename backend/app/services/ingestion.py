from io import BytesIO
from pathlib import Path
from typing import Tuple

from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".txt", ".pdf"}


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

    # Digital PDF text extraction via pypdf
    reader = PdfReader(BytesIO(content))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n".join(p for p in pages if p).strip()
    if not text:
        raise ValueError(
            "No embedded text found in PDF. This looks like a scanned PDF—OCR fallback is required."
        )
    return text, "local_pypdf"