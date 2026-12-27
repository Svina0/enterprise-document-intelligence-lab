"""
Sprint 4 Increment 2 — Reproducible OCR & Extraction Evaluation Harness.
Compares raw PSM 3 baseline vs preprocessed domain-aware OCR + hardened regexes.
"""
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.classification import classify_document
from app.services.extraction import extract_fields
from app.services.ingestion import extract_document_from_upload
from app.services.validation import validate_document


CASES: List[Dict[str, Any]] = [
    {
        "case_id": "INS-IMG-01",
        "domain": "insurance",
        "path": Path(r"C:\Users\Acer\Downloads\Agentic AI in Action Hands On with LangChain\claim_form.jpg"),
        "expected_type": "Claim Form",
        "expected_fields": {
            "claim_reference": "CLM-4012",
            "policy_number": "POL-88210",
            "applicant_name": "Sneha Deshpande",
            "coverage_type": "Motor Comprehensive",
            "loss_date": "2026-12-10",
            "amount": "42500.00",
        },
    },
    {
        "case_id": "GOV-IMG-01",
        "domain": "govtech",
        "path": Path(r"C:\Users\Acer\Downloads\Agentic AI in Action Hands On with LangChain\ferfar_record.jpg"),
        "expected_type": "Ferfar / Mutation Application",
        "expected_fields": {
            "district": "सातारा",
            "taluka": "कराड",
            "village": "विंग",
            "survey_number": "221",
            "mutation_ref": "FER-102",
            "land_area": "1.45 हेक्टर",
            "proposed_change_type": "वारस नोंद",
            "record_date": "2026-12-10",
        },
    },
]


def _normalize_cmp(val: str) -> str:
    return " ".join(val.replace("\u200d", "").strip().split())


def evaluate_mode(case: Dict[str, Any], mode_name: str, psm: int, lang: str, preprocess: bool) -> Dict[str, Any]:
    raw_bytes = case["path"].read_bytes()
    t0 = time.perf_counter()
    ing = extract_document_from_upload(
        filename=case["path"].name,
        content=raw_bytes,
        domain=case["domain"],
        psm_override=psm,
        lang_override=lang,
        preprocess=preprocess,
    )
    cls = classify_document(case["case_id"], ing["text"], case["domain"])
    ext = extract_fields(case["case_id"], ing["text"], cls.document_type, cls.rule_version, case["domain"])
    val = validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, case["domain"])
    total_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    expected = case["expected_fields"]
    got = ext.extracted_fields
    matched = 0
    mismatches = {}
    for k, exp_v in expected.items():
        got_v = got.get(k)
        if got_v is not None and _normalize_cmp(str(got_v)) == _normalize_cmp(str(exp_v)):
            matched += 1
        else:
            mismatches[k] = {"expected": exp_v, "got": got_v}

    recall = round(matched / len(expected), 4)
    return {
        "case_id": case["case_id"],
        "mode": mode_name,
        "detected_format": ing["metadata"]["detected_format"],
        "extension_mismatch": ing["metadata"]["extension_mismatch"],
        "lang": lang,
        "psm": psm,
        "preprocess": preprocess,
        "latency_ms": total_ms,
        "classification_correct": cls.document_type == case["expected_type"],
        "predicted_type": cls.document_type,
        "validation_passed": val.passed,
        "review_required": val.review_required,
        "fields_matched": matched,
        "fields_total": len(expected),
        "field_recall": recall,
        "extracted_fields": got,
        "mismatches": mismatches,
    }


def main() -> None:
    results = []
    for case in CASES:
        if not case["path"].exists():
            print(f"[SKIP] Missing image: {case['path']}")
            continue

        # 1. Baseline: raw PSM 3 eng+mar (Sprint 4 Inc 1)
        results.append(evaluate_mode(case, "baseline_raw_psm3", psm=3, lang="eng+mar", preprocess=False))

        # 2. Improved: preprocessed domain-aware PSM (Sprint 4 Inc 2)
        imp_lang = "eng" if case["domain"] == "insurance" else "eng+mar"
        imp_psm = 6 if case["domain"] == "insurance" else 4
        results.append(evaluate_mode(case, "improved_preprocessed", psm=imp_psm, lang=imp_lang, preprocess=True))

        # 3. Ablation: raw domain-aware PSM (isolates preprocessing impact vs PSM impact)
        results.append(evaluate_mode(case, "ablation_raw_tuned_psm", psm=imp_psm, lang=imp_lang, preprocess=False))

    out_path = REPO_ROOT / "docs" / "testing" / "sprint4_ocr_eval_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== SPRINT 4 INCREMENT 2 OCR EVALUATION SUMMARY ===")
    for r in results:
        print(
            f"{r['case_id']} | fmt={r['detected_format']}(mismatch={r['extension_mismatch']}) | "
            f"{r['mode']:23s} | PSM {r['psm']} | {r['latency_ms']:7.1f} ms | "
            f"cls={r['classification_correct']} | val_pass={r['validation_passed']} | rev={r['review_required']} | "
            f"recall={r['fields_matched']}/{r['fields_total']} ({r['field_recall']*100:.1f}%) | "
            f"mismatches={list(r['mismatches'].keys())}"
        )
    print(f"Saved report -> {out_path}")


if __name__ == "__main__":
    main()
