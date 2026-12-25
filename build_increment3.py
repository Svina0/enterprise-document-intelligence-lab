import json
from pathlib import Path

# 1. GovTech 7/12 & Ferfar synthetic taxonomy (proposed POC categories only)
govtech_taxonomy = {
    "domain": "govtech",
    "rule_version": "gov-mh-v1.0.0",
    "note": "Proposed synthetic POC taxonomy for Maharashtra 7/12 & Ferfar review. Not an official government taxonomy.",
    "categories": [
        {
            "category_id": "GOV-01",
            "document_type": "7/12 Extract",
            "document_subtype": "Satbara Utara",
            "description": "Synthetic land record extract (७/१२ उतारा).",
            "keywords": ["7/12", "७/१२", "satbara", "सातबारा", "उतारा"],
            "required_fields": ["district", "taluka", "village", "survey_number"],
            "optional_fields": ["land_area", "record_date"],
            "validation_rules": {"record_date": "date"},
            "review_triggers": ["missing_required_field", "human_verification_required"]
        },
        {
            "category_id": "GOV-02",
            "document_type": "Ferfar / Mutation Application",
            "document_subtype": "Mutation Notice / Entry",
            "description": "Synthetic mutation application or entry (फेरफार अर्ज/नोंद).",
            "keywords": ["ferfar", "फेरफार", "mutation", "नोंद"],
            "required_fields": ["village", "survey_number", "mutation_ref"],
            "optional_fields": ["district", "taluka", "proposed_change_type", "record_date"],
            "validation_rules": {"record_date": "date"},
            "review_triggers": ["missing_required_field", "authorized_officer_review_required"]
        },
        {
            "category_id": "GOV-03",
            "document_type": "Sale Deed",
            "document_subtype": "Transfer Instrument",
            "description": "Synthetic sale deed supporting mutation review (खरेदीखत).",
            "keywords": ["sale deed", "खरेदीखत", "deed of sale"],
            "required_fields": ["survey_number", "record_date"],
            "optional_fields": ["village", "district", "land_area"],
            "validation_rules": {"record_date": "date"},
            "review_triggers": ["missing_required_field"]
        },
        {
            "category_id": "GOV-04",
            "document_type": "Land Record Correction Request",
            "document_subtype": "Rectification Application",
            "description": "Synthetic request proposing a correction to a land record.",
            "keywords": ["correction request", "rectification", "दुरुस्ती अर्ज", "दुरुस्ती"],
            "required_fields": ["survey_number", "proposed_change_type"],
            "optional_fields": ["village", "mutation_ref", "record_date"],
            "validation_rules": {},
            "review_triggers": ["missing_required_field", "never_auto_modify_official_record"]
        },
        {
            "category_id": "GOV-10",
            "document_type": "Other / Unclassified",
            "document_subtype": "Manual Triage",
            "description": "Unclassified GovTech intake document.",
            "keywords": [],
            "required_fields": [],
            "optional_fields": [],
            "validation_rules": {},
            "review_triggers": ["unclassified_document"]
        }
    ]
}

gov_cfg_path = Path("backend/app/config/govtech_taxonomy_v1.json")
gov_cfg_path.write_text(json.dumps(govtech_taxonomy, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Created {gov_cfg_path}")

# 2. Synthetic GovTech samples (English + Marathi Unicode)
gov_samples = [
    {
        "document_id": "GOV-S01",
        "domain": "govtech",
        "text": "Synthetic 7/12 extract (७/१२ उतारा). District: Raigad, Taluka: Panvel, Village: Khanda, Survey: 104/2, Area: 1.25 Ha, Date: 2026-12-01."
    },
    {
        "document_id": "GOV-S02",
        "domain": "govtech",
        "text": "फेरफार अर्ज (Ferfar mutation). जिल्हा: सातारा, तालुका: कराड, गाव: विंग, गट क्रमांक: 221, फेरफार क्रमांक: FER-908, तारीख: 2026-12-10."
    },
    {
        "document_id": "GOV-S03",
        "domain": "govtech",
        "text": "Land record correction request for Survey: 88/1, Change: Name Spelling Rectification (no automated modification)."
    }
]
gov_samples_path = Path("data/synthetic/govtech_samples_v1.json")
gov_samples_path.parent.mkdir(parents=True, exist_ok=True)
gov_samples_path.write_text(json.dumps(gov_samples, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Created {gov_samples_path}")

# 3. Update classification.py to support both insurance and govtech
cls_code = '''import json
from pathlib import Path
from typing import Dict, List

from app.models import ClassificationResult

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
DOMAIN_CONFIGS = {
    "insurance": CONFIG_DIR / "insurance_taxonomy_v1.json",
    "govtech": CONFIG_DIR / "govtech_taxonomy_v1.json",
}


def load_taxonomy(domain: str = "insurance") -> Dict:
    cfg_path = DOMAIN_CONFIGS.get(domain)
    if not cfg_path or not cfg_path.exists():
        raise ValueError(f"Unsupported domain '{domain}'. Available: {list(DOMAIN_CONFIGS.keys())}")
    with open(cfg_path, "r", encoding="utf-8") as f:
        return json.load(f)


def classify_document(document_id: str, text: str, domain: str = "insurance") -> ClassificationResult:
    taxonomy = load_taxonomy(domain)
    lowered = text.lower()

    matches: List[tuple] = []
    unclassified = None
    for cat in taxonomy["categories"]:
        if cat["document_type"] == "Other / Unclassified":
            unclassified = cat
            continue
        hit_keywords = [kw for kw in cat["keywords"] if kw.lower() in lowered]
        if hit_keywords:
            matches.append((cat, hit_keywords))

    if not matches:
        chosen = unclassified
        matched_kw: List[str] = []
        ambiguous = False
        review_rec = "Human Review Required - no recognized category keywords."
    else:
        matches.sort(key=lambda item: len(item[1]), reverse=True)
        chosen, matched_kw = matches[0]
        ambiguous = len(matches) > 1
        if domain == "govtech":
            review_rec = "Human Review Required - official land records are never auto-modified."
        elif ambiguous:
            review_rec = "Human Review Required - multiple categories matched."
        else:
            review_rec = "Proceed to extraction and rule validation."

    return ClassificationResult(
        document_id=document_id,
        domain=domain,
        category_id=chosen["category_id"],
        document_type=chosen["document_type"],
        document_subtype=chosen["document_subtype"],
        matched_keywords=matched_kw,
        ambiguous=ambiguous,
        result_source="deterministic_rule_baseline",
        rule_version=taxonomy["rule_version"],
        model_version=None,
        review_recommendation=review_rec,
    )
'''
Path("backend/app/services/classification.py").write_text(cls_code, encoding="utf-8")
print("Updated backend/app/services/classification.py")

# 4. Update extraction.py to support Marathi + English GovTech fields
ext_code = '''import re
from typing import Any, Dict

from app.models import ExtractionResult

DATE_RE = re.compile(r"\\b(\\d{4}-\\d{2}-\\d{2}|\\d{2}/\\d{2}/\\d{4})\\b")
CLAIM_RE = re.compile(r"\\b(CLM-\\d{3,})\\b", re.IGNORECASE)
POLICY_RE = re.compile(r"\\b(POL-\\d{3,})\\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:INR|USD|\\$)\\s?([0-9,]+(?:\\.\\d{1,2})?)", re.IGNORECASE)
APPLICANT_RE = re.compile(r"Applicant:\\s*([A-Za-z ]+?)(?:\\s+on\\s+|\\s+for\\s+|\\.|,|$)", re.IGNORECASE)
PROVIDER_RE = re.compile(r"Provider:\\s*([A-Za-z ]+?)(?:\\s+dated\\s+|\\s+amount\\s+|\\.|,|$)", re.IGNORECASE)
COVERAGE_RE = re.compile(r"coverage:\\s*([A-Za-z ]+?)(?:\\.|,|$)", re.IGNORECASE)

# GovTech (English + Marathi labels)
DISTRICT_RE = re.compile(r"(?:District|जिल्हा):\\s*([^,\\n\\.]+)", re.IGNORECASE)
TALUKA_RE = re.compile(r"(?:Taluka|तालुका):\\s*([^,\\n\\.]+)", re.IGNORECASE)
VILLAGE_RE = re.compile(r"(?:Village|गाव):\\s*([^,\\n\\.]+)", re.IGNORECASE)
SURVEY_RE = re.compile(r"(?:Survey|Gat|गट क्रमांक|सर्वे क्रमांक):\\s*([^,\\n\\.]+)", re.IGNORECASE)
MUTATION_RE = re.compile(r"(?:Mutation|Ferfar Ref|फेरफार क्रमांक):\\s*([^,\\n\\.]+)", re.IGNORECASE)
AREA_RE = re.compile(r"(?:Area|क्षेत्र):\\s*([^,\\n\\.]+)", re.IGNORECASE)
CHANGE_RE = re.compile(r"(?:Change|Proposed Change|बदल):\\s*([^,\\n\\.]+)", re.IGNORECASE)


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
'''
Path("backend/app/services/extraction.py").write_text(ext_code, encoding="utf-8")
print("Updated backend/app/services/extraction.py")

# 5. Update validation.py to always require human review for GovTech land records
val_code = '''from typing import Dict, List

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
'''
Path("backend/app/services/validation.py").write_text(val_code, encoding="utf-8")
print("Updated backend/app/services/validation.py")

# 6. Append GovTech Marathi Unicode test to test_api.py
test_path = Path("backend/tests/test_api.py")
txt = test_path.read_text(encoding="utf-8")
if "test_govtech_marathi_ferfar_extraction" not in txt:
    extra = '''

def test_govtech_marathi_ferfar_extraction():
    r = client.post(
        "/api/v1/documents/process",
        json={
            "document_id": "GOV-T01",
            "domain": "govtech",
            "text": "फेरफार अर्ज. जिल्हा: सातारा, तालुका: कराड, गाव: विंग, गट क्रमांक: 221, फेरफार क्रमांक: FER-908, तारीख: 2026-12-10.",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["classification"]["document_type"] == "Ferfar / Mutation Application"
    assert body["extraction"]["extracted_fields"]["district"] == "सातारा"
    assert body["extraction"]["extracted_fields"]["mutation_ref"] == "FER-908"
    assert body["validation"]["review_required"] is True
    assert body["review_id"] is not None
'''
    test_path.write_text(txt + extra, encoding="utf-8")
    print("Added test_govtech_marathi_ferfar_extraction to backend/tests/test_api.py")

print("\\nSprint 2 Increment 3 (GovTech 7/12 & Ferfar adapter) built successfully.")
