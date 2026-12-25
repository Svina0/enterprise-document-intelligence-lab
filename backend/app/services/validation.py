from typing import Dict, List

from app.models import ValidationIssue, ValidationResult
from app.services.classification import load_taxonomy


def validate_document(
    document_type: str,
    extracted_fields: Dict,
    ambiguous: bool,
    domain: str = "insurance",
) -> ValidationResult:
    taxonomy = load_taxonomy(domain)
    cat_cfg = next(
        (c for c in taxonomy["categories"] if c["document_type"] == document_type),
        None,
    )

    issues: List[ValidationIssue] = []
    reasons: List[str] = []

    if not cat_cfg or document_type == "Other / Unclassified":
        issues.append(
            ValidationIssue(
                field="document_type",
                code="UNCLASSIFIED",
                message="Document could not be confidently classified under baseline rules.",
            )
        )
        reasons.append("Unclassified document requires human triage.")
        return ValidationResult(passed=False, issues=issues, review_required=True, review_reasons=reasons)

    if ambiguous:
        reasons.append("Multiple category keywords matched; verify classification.")

    for req_field in cat_cfg.get("required_fields", []):
        if not extracted_fields.get(req_field):
            issues.append(
                ValidationIssue(
                    field=req_field,
                    code="MISSING_REQUIRED_FIELD",
                    message=f"Required field '{req_field}' is missing.",
                )
            )
            reasons.append(f"Missing required field: {req_field}")

    if domain == "govtech":
        reasons.append("GovTech policy: authorized human review required; never auto-modify 7/12 records.")

    passed = len(issues) == 0
    review_required = (not passed) or ambiguous or (domain == "govtech")

    return ValidationResult(
        passed=passed,
        issues=issues,
        review_required=review_required,
        review_reasons=reasons,
    )
