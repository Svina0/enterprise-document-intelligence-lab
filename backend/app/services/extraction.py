import re
from typing import Any, Dict

from app.models import ExtractionResult

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b")
CLAIM_RE = re.compile(r"\b(CLM-?\d{3,})\b", re.IGNORECASE)
POLICY_RE = re.compile(r"\b(POL-?\d{3,})\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:INR|USD|\$)\s?([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)
APPLICANT_RE = re.compile(
    r"\bApplicant(?:\s+Name)?\s*[:\-]\s*([A-Za-z][A-Za-z .'-]+?)(?:\s+on\s+|\s+for\s+|\.|,|\n|$)",
    re.IGNORECASE,
)
PROVIDER_RE = re.compile(
    r"\bProvider\s*[:\-]\s*([A-Za-z][A-Za-z .'-]+?)(?:\s+dated\s+|\s+amount\s+|\.|,|\n|$)",
    re.IGNORECASE,
)
COVERAGE_RE = re.compile(
    r"\bCoverage(?:\s+Type)?\s*[:\-]\s*([A-Za-z][A-Za-z0-9 /&()-]+?)(?:\.|,|\n|$)",
    re.IGNORECASE,
)

# GovTech (English + Marathi labels)
DISTRICT_RE = re.compile(r"(?:District|जिल्हा)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
TALUKA_RE = re.compile(r"(?:Taluka|तालुका)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
VILLAGE_RE = re.compile(r"(?:Village|गाव)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
SURVEY_RE = re.compile(r"(?:Survey(?:\s+No\.?)?|Gat(?:\s+No\.?)?|गट क्रमांक|सर्वे क्रमांक)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
MUTATION_RE = re.compile(r"(?:Mutation(?:\s+Ref\.?)?|Ferfar Ref(?:\.?)?|फेरफार क्रमांक)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
AREA_RE = re.compile(r"(?:Area|क्षेत्र)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)
CHANGE_RE = re.compile(r"(?:Change|Proposed Change|बदल)\s*[:\-]\s*([^,\n\.।]+)", re.IGNORECASE)


def extract_fields(
    document_id: str,
    text: str,
    document_type: str,
    rule_version: str,
    domain: str = "insurance",
) -> ExtractionResult:
    fields: Dict[str, Any] = {}
    date_match = DATE_RE.search(text)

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
            m = regex.search(text)
            if m:
                fields[key] = m.group(1).strip()
        if date_match:
            fields["record_date"] = date_match.group(1)
    else:
        for key, regex, upper in [
            ("claim_reference", CLAIM_RE, True),
            ("policy_number", POLICY_RE, True),
            ("applicant_name", APPLICANT_RE, False),
            ("provider_name", PROVIDER_RE, False),
            ("coverage_type", COVERAGE_RE, False),
        ]:
            m = regex.search(text)
            if m:
                fields[key] = m.group(1).upper() if upper else m.group(1).strip()
        am = AMOUNT_RE.search(text)
        if am:
            fields["amount"] = am.group(1).replace(",", "")
        if date_match:
            d_val = date_match.group(1)
            if document_type == "Claim Form":
                fields["loss_date"] = d_val
            elif document_type in {"Policy Document", "Policy Schedule", "Policy Endorsement", "Coverage Declaration"}:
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