import re
from typing import Any, Dict

from app.models import ExtractionResult

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Insurance regexes (tolerant of OCR table pipe borders and spacing)
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b")
CLAIM_RE = re.compile(r"\b(CLM[-\s]?\d{3,})\b", re.IGNORECASE)
POLICY_RE = re.compile(r"\b(POL[-\s]?\d{3,})\b", re.IGNORECASE)
AMOUNT_RE = re.compile(
    r"(?:INR|Rs\.?|₹|USD|\$)\s*([0-9,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
APPLICANT_RE = re.compile(
    r"\bApplicant(?:\s+Name)?\s*[:\-]\s*\|?\s*([A-Za-z][A-Za-z .'-]+?)(?=\s+on\s+|\s+for\s+|[\.,\n\|]|$)",
    re.IGNORECASE,
)
PROVIDER_RE = re.compile(
    r"\bProvider\s*[:\-]\s*\|?\s*([A-Za-z][A-Za-z .'-]+?)(?=\s+dated\s+|\s+amount\s+|[\.,\n\|]|$)",
    re.IGNORECASE,
)
COVERAGE_RE = re.compile(
    r"\bCoverage(?:\s+Type)?\s*[:\-]\s*\|?\s*([A-Za-z][A-Za-z0-9 /&()-]+?)(?=[\.,\n\|]|$)",
    re.IGNORECASE,
)

# GovTech stop-boundary lookahead: stops at delimiters/next labels while preserving decimals (e.g. 1.45)
GOV_STOP = (
    r"(?=\s*(?:[,\n।\|]|\.(?!\d)|"
    r"(?:District|Taluka|Village|Survey(?:\s+No\.?)?|Gat(?:\s+No\.?)?|"
    r"Mutation(?:\s+Ref\.?)?|Ferfar(?:\s+Ref\.?)?|Area|Proposed\s+Change|Change|Date|"
    r"जिल्हा|तालुका|गाव|गट\s*क्र(?:मा[ं]?क|\.?)|सर्वे\s*क्र(?:मा[ं]?क|\.?)|"
    r"फेरफार\s*क्र(?:मा[ं]?क|\.?)|क्षेत्र|बद[्]?ल|तारीख|अर्जदाराचे)\s*[:\-]|$))"
)

DISTRICT_RE = re.compile(rf"(?:District|जिल्हा)\s*[:\-]\s*\|?\s*(.+?){GOV_STOP}", re.IGNORECASE)
TALUKA_RE = re.compile(rf"(?:Taluka|तालुका)\s*[:\-]\s*\|?\s*(.+?){GOV_STOP}", re.IGNORECASE)
VILLAGE_RE = re.compile(rf"(?:Village|गाव)\s*[:\-]\s*\|?\s*(.+?){GOV_STOP}", re.IGNORECASE)
SURVEY_RE = re.compile(
    r"(?:Survey(?:\s+No\.?)?|Gat(?:\s+No\.?)?|गट\s*क्र(?:मा[ं]?क|\.?)|सर्वे\s*क्र(?:मा[ं]?क|\.?))\s*[:\-]?\s*\|?\s*([0-9]+[0-9A-Za-z/\-]*)",
    re.IGNORECASE,
)
MUTATION_RE = re.compile(
    r"(?:Mutation(?:\s+Ref\.?)?|Ferfar(?:\s+Ref\.?)?|फेरफार\s*क्र(?:मा[ं]?क|\.?))\s*[:\-]\s*\|?\s*([A-Za-z0-9][A-Za-z0-9/\-]+)",
    re.IGNORECASE,
)
MUTATION_ID_FALLBACK_RE = re.compile(r"\b((?:FER|MUT)-?\d{2,})\b", re.IGNORECASE)
AREA_RE = re.compile(rf"(?:Area|क्षेत्र)\s*[:\-]\s*\|?\s*(.+?){GOV_STOP}", re.IGNORECASE)
CHANGE_RE = re.compile(
    rf"(?:Proposed\s+Change|Change|बद[्]?ल)\s*[:\-]\s*\|?\s*(.+?){GOV_STOP}",
    re.IGNORECASE,
)


def _normalize_ocr_text(text: str) -> str:
    """Normalize Devanagari numerals and OCR visarga punctuation without mutating Marathi words."""
    normalized = text.translate(DEVANAGARI_DIGITS)
    normalized = re.sub(r"(?<=[\u0900-\u097F])ः(?=\s)", ":", normalized)
    return normalized


def _clean_value(value: str) -> str:
    return value.strip(" |:;-_\t\r\n")


def extract_fields(
    document_id: str,
    text: str,
    document_type: str,
    rule_version: str,
    domain: str = "insurance",
) -> ExtractionResult:
    norm_text = _normalize_ocr_text(text)
    fields: Dict[str, Any] = {}
    date_match = DATE_RE.search(norm_text)

    if domain == "govtech":
        for key, regex in [
            ("district", DISTRICT_RE),
            ("taluka", TALUKA_RE),
            ("village", VILLAGE_RE),
            ("survey_number", SURVEY_RE),
            ("mutation_ref", MUTATION_RE),
            ("land_area", AREA_RE),
            ("proposed_change_type", CHANGE_RE),
        ]:
            m = regex.search(norm_text)
            if m:
                cleaned = _clean_value(m.group(1))
                if cleaned:
                    fields[key] = cleaned

        # Fallback: recover structured FER-/MUT- code even if OCR corrupted the Marathi label
        if "mutation_ref" not in fields:
            mf = MUTATION_ID_FALLBACK_RE.search(norm_text)
            if mf:
                fields["mutation_ref"] = mf.group(1).upper()

        if date_match:
            fields["record_date"] = date_match.group(1)
    else:
        for key, regex, is_id in [
            ("claim_reference", CLAIM_RE, True),
            ("policy_number", POLICY_RE, True),
            ("applicant_name", APPLICANT_RE, False),
            ("provider_name", PROVIDER_RE, False),
            ("coverage_type", COVERAGE_RE, False),
        ]:
            m = regex.search(norm_text)
            if m:
                val = _clean_value(m.group(1))
                if is_id:
                    val = re.sub(r"\s+", "-", val.upper())
                if val:
                    fields[key] = val

        am = AMOUNT_RE.search(norm_text)
        if am:
            fields["amount"] = am.group(1).replace(",", "")

        if date_match:
            d_val = date_match.group(1)
            if document_type == "Claim Form":
                fields["loss_date"] = d_val
            elif document_type in {
                "Policy Document",
                "Policy Schedule",
                "Policy Endorsement",
                "Coverage Declaration",
            }:
                fields["effective_date"] = d_val
            elif document_type == "New Business Application":
                fields["submission_date"] = d_val
            elif document_type == "Medical Report":
                fields["service_date"] = d_val
            else:
                fields["document_date"] = d_val

    return ExtractionResult(
        document_id=document_id,
        domain=domain,
        document_type=document_type,
        extracted_fields=fields,
        extraction_source="deterministic_regex_baseline",
        rule_version=rule_version,
    )
