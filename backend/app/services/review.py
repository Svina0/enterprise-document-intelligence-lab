import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database import get_connection
from app.services.audit import record_audit_event

FINAL_DECISIONS = {"Approved", "Rejected"}


def create_review_item(
    document_id: str,
    reasons: List[str],
    original_values: Dict[str, Any],
) -> str:
    review_id = f"REV-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO reviews
            (review_id, document_id, status, reasons_json, original_values_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                review_id,
                document_id,
                "Pending Review",
                json.dumps(reasons, ensure_ascii=False),
                json.dumps(original_values, ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return review_id


def list_reviews() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM reviews ORDER BY created_at DESC").fetchall()
    finally:
        conn.close()
    return [_format_review(r) for r in rows]


def get_review(review_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
    finally:
        conn.close()
    return _format_review(row) if row else None


def submit_decision(
    review_id: str,
    decision: str,
    reviewer_id: str,
    reason: str,
    proposed_corrections: Optional[Dict[str, Any]],
    rule_version: Optional[str] = None,
) -> Dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
        if not row:
            raise KeyError(f"Review '{review_id}' not found.")
        if row["status"] in FINAL_DECISIONS:
            raise ValueError(f"Review '{review_id}' already finalized as '{row['status']}'.")

        resolved_rule_version = rule_version
        if not resolved_rule_version:
            doc_row = conn.execute(
                "SELECT rule_version FROM documents WHERE document_id = ?",
                (row["document_id"],),
            ).fetchone()
            resolved_rule_version = doc_row["rule_version"] if doc_row else "unknown"

        now = datetime.now(timezone.utc).isoformat()
        corrected_json = (
            json.dumps(proposed_corrections, ensure_ascii=False)
            if proposed_corrections is not None
            else row["corrected_values_json"]
        )
        conn.execute(
            """
            UPDATE reviews
            SET status = ?, corrected_values_json = ?, reviewer_id = ?, decision_reason = ?, decided_at = ?
            WHERE review_id = ?
            """,
            (decision, corrected_json, reviewer_id, reason, now, review_id),
        )
        conn.commit()
    finally:
        conn.close()

    audit_id = record_audit_event(
        document_id=row["document_id"],
        event_type="REVIEW_DECISION",
        actor=f"{reviewer_id} (non_authenticated_demo)",
        payload={
            "review_id": review_id,
            "previous_status": row["status"],
            "new_status": decision,
            "reason": reason,
            "original_values": json.loads(row["original_values_json"]),
            "proposed_corrections": proposed_corrections,
        },
        rule_version=resolved_rule_version,
    )
    updated = get_review(review_id)
    updated["audit_event_id"] = audit_id
    return updated


def _format_review(row) -> Dict[str, Any]:
    return {
        "review_id": row["review_id"],
        "document_id": row["document_id"],
        "status": row["status"],
        "reasons": json.loads(row["reasons_json"]),
        "original_values": json.loads(row["original_values_json"]),
        "corrected_values": json.loads(row["corrected_values_json"]) if row["corrected_values_json"] else None,
        "reviewer_id": row["reviewer_id"],
        "decision_reason": row["decision_reason"],
        "decided_at": row["decided_at"],
        "created_at": row["created_at"],
    }
