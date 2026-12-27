from io import BytesIO
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import DB_PATH, init_db
from app.main import app
from app.services.extraction import extract_fields
from app.services.ingestion import MAX_UPLOAD_BYTES

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    for _ in range(2):
        if DB_PATH.exists():
            try:
                os.remove(DB_PATH)
            except PermissionError:
                pass
    init_db()
    yield


def _make_synthetic_claim_png() -> bytes:
    img = Image.new("RGB", (1400, 620), color="white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = ImageFont.load_default(size=28)

    lines = [
        "FIRST NOTICE OF LOSS (FNOL) - CLAIM FORM",
        "Claim Reference: CLM-7741",
        "Policy Number: POL-55120",
        "Applicant Name: Aarav Kulkarni",
        "Coverage Type: Motor Comprehensive",
        "Date of Loss: 2026-12-18",
        "Claimed Amount: INR 31,200.00",
    ]
    y = 40
    for line in lines:
        draw.text((45, y), line, fill="black", font=font)
        y += 75
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_upload_rejects_spoofed_magic_bytes():
    fake_jpg = b"MZ\x90\x00not_a_real_jpeg_executable_payload"
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "SEC-SPOOF-1", "domain": "insurance"},
        files={"file": ("claim_fake.jpg", fake_jpg, "image/jpeg")},
    )
    assert r.status_code == 400
    assert "valid image signature" in r.json()["detail"]


def test_upload_flags_misnamed_png_as_jpg_in_audit():
    png_bytes = _make_synthetic_claim_png()
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "SEC-MISMATCH-1", "domain": "insurance"},
        files={"file": ("misnamed_claim.jpg", png_bytes, "image/jpeg")},
    )
    assert r.status_code == 200
    meta = r.json()["ingestion_metadata"]
    assert meta["detected_format"] == "png"
    assert meta["extension_mismatch"] is True


def test_upload_rejects_oversized_file():
    oversized = b"A" * (MAX_UPLOAD_BYTES + 1024)
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "SEC-BIG-1", "domain": "insurance"},
        files={"file": ("huge.txt", oversized, "text/plain")},
    )
    assert r.status_code == 413


def test_upload_rejects_unsupported_extension():
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "SEC-EXT-1", "domain": "insurance"},
        files={"file": ("malware.exe", b"MZpayload", "application/octet-stream")},
    )
    assert r.status_code == 400
    assert "Unsupported file type" in r.json()["detail"]


def test_upload_rejects_invalid_domain_before_processing():
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "SEC-DOM-1", "domain": "invalid_domain"},
        files={"file": ("note.txt", b"Claim CLM-1001 on 2026-12-01", "text/plain")},
    )
    assert r.status_code == 400
    assert "Unsupported domain" in r.json()["detail"]


def test_upload_txt_logs_provenance_in_audit():
    payload = b"First Notice of Loss claim CLM-5001 Policy POL-2001 on 2026-12-15 INR 12,000"
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "UPL-TXT-1", "domain": "insurance"},
        files={"file": ("fnol.txt", payload, "text/plain")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ingestion_metadata"]["extraction_method"] == "local_utf8_text"
    assert len(body["ingestion_metadata"]["file_sha256"]) == 64

    audit = client.get("/api/v1/audit/UPL-TXT-1").json()["events"]
    assert audit[0]["payload"]["ingestion"]["extraction_method"] == "local_utf8_text"
    assert audit[0]["payload"]["ingestion"]["file_sha256"] == body["ingestion_metadata"]["file_sha256"]


def test_extraction_recovers_all_fields_from_noisy_marathi_ocr():
    noisy_ocr = (
        "फेरफार नोंदवही (नमुना ६)\n"
        "| क्षेत्र: 1.45 हेक्टर बद्लः वारस नोंद\n"
        "जिल्हा: सातारा | तालुका: कराड गाव: विंग |\n"
        "| गट क्रमाक: २२१ ae क्रमाक: | FER-102\n"
        "| तारीख: 2026-12-10"
    )
    res = extract_fields("MAR-NOISY-1", noisy_ocr, "Ferfar / Mutation Application", "gov-mh-v1.0.0", "govtech")
    f = res.extracted_fields
    assert f["district"] == "सातारा"
    assert f["taluka"] == "कराड"
    assert f["village"] == "विंग"
    assert f["survey_number"] == "221"
    assert f["mutation_ref"] == "FER-102"
    assert f["land_area"] == "1.45 हेक्टर"
    assert f["proposed_change_type"] == "वारस नोंद"
    assert f["record_date"] == "2026-12-10"


def test_upload_synthetic_png_end_to_end_ocr():
    png_bytes = _make_synthetic_claim_png()
    r = client.post(
        "/api/v1/documents/upload",
        data={"document_id": "OCR-E2E-1", "domain": "insurance"},
        files={"file": ("synthetic_claim.png", png_bytes, "image/png")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["classification"]["document_type"] == "Claim Form"
    assert body["ingestion_metadata"]["extraction_method"] == "local_tesseract_ocr_preprocessed"
    assert body["ingestion_metadata"]["ocr_psm"] == 6
    assert body["extraction"]["extracted_fields"]["claim_reference"] == "CLM-7741"
    assert body["extraction"]["extracted_fields"]["policy_number"] == "POL-55120"
    assert body["extraction"]["extracted_fields"]["applicant_name"] == "Aarav Kulkarni"
    assert body["extraction"]["extracted_fields"]["loss_date"] == "2026-12-18"
    assert body["validation"]["passed"] is True
