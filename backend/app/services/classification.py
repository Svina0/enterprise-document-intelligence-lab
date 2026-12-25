import json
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
