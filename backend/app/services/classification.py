import json
from pathlib import Path
from typing import Dict, List

from app.models import ClassificationResult

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "insurance_taxonomy_v1.json"


def load_taxonomy(domain: str = "insurance") -> Dict:
    if domain != "insurance":
        raise ValueError(f"Domain '{domain}' adapter not enabled yet. Use 'insurance' in Increment 1.")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def classify_document(document_id: str, text: str, domain: str = "insurance") -> ClassificationResult:
    taxonomy = load_taxonomy(domain)
    lowered = text.lower()

    matches: List[tuple] = []
    unclassified = None
    for cat in taxonomy["categories"]:
        if cat["category_id"] == "CAT-20":
            unclassified = cat
            continue
        hit_keywords = [kw for kw in cat["keywords"] if kw in lowered]
        if hit_keywords:
            matches.append((cat, hit_keywords))

    if not matches:
        chosen = unclassified
        matched_kw: List[str] = []
        ambiguous = False
        review_rec = "Human Review Required - no recognized category keywords."
    else:
        # Sort by number of keyword hits descending for deterministic selection
        matches.sort(key=lambda item: len(item[1]), reverse=True)
        chosen, matched_kw = matches[0]
        ambiguous = len(matches) > 1
        review_rec = (
            "Human Review Required - multiple categories matched."
            if ambiguous
            else "Proceed to extraction and rule validation."
        )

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
