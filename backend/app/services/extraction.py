import re
from typing import Any, Dict

from app.models import ExtractionResult

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b")
CLAIM_RE = re.compile(r"\b(CLM-\d{3,})\b", re.IGNORECASE)
POLICY_RE = re.compile(r"\b(POL-\d{3,})\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:INR|USD|\$)\s?([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)
APPLICANT_RE = re.compile(r"Applicant:\s*([A-Za-z ]+?)(?:\s+on\s+|\s+for\s+|\.|,|$)", re.IGNORECASE)
PROVIDER_RE = re.compile(r"Provider:\s*([A-Za-z ]+?)(?:\s+dated\s+|\s+amount\s+|\.|,|$)", re.IGNORECASE)
COVERAGE_RE = re.compile(r"coverage:\s*([A-Za-z ]+?)(?:\.|,|$)", re.IGNORECASE)


def extract_fields(
    document_id: str,
    text: str,
    document_type: str,
    rule_version: str,
    domain: str = "insurance",
) -> ExtractionResult:
    fields: Dict[str, Any] = {}

    date_match = DATE_RE.search(text)
    claim_match = CLAIM_RE.search(text)
    policy_match = POLICY_RE.search(text)
    amount_match = AMOUNT_RE.search(text)
    applicant_match = APPLICANT_RE.search(text)
    provider_match = PROVIDER_RE.search(text)
    coverage_match = COVERAGE_RE.search(text)

    if claim_match:
        fields["claim_reference"] = claim_match.group(1).upper()
    if policy_match:
        fields["policy_number"] = policy_match.group(1).upper()
    if amount_match:
        fields["amount"] = amount_match.group(1).replace(",", "")
    if applicant_match:
        fields["applicant_name"] = applicant_match.group(1).strip()
    if provider_match:
        fields["provider_name"] = provider_match.group(1).strip()
    if coverage_match:
        fields["coverage_type"] = coverage_match.group(1).strip()

    if date_match:
        d_val = date_match.group(1)
        if document_type == "Claim Form":
            fields["loss_date"] = d_val
        elif document_type == "Policy Document":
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
