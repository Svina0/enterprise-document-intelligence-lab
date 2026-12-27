import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database import get_connection


def record_audit_event(
    document_id: str,
    event_type: str,
    actor: str,
    payload: Dict[str, Any],
    rule_version: str,
    model_version: Optional[str] = None,
) -> str:
    event_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO audit_events
            (audit_event_id, document_id, event_type, actor, payload_json, rule_version, model_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                document_id,
                event_type,
                actor,
                json.dumps(payload, ensure_ascii=False),
                rule_version,
                model_version,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return event_id


def get_audit_history(document_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE document_id = ? ORDER BY created_at ASC",
            (document_id,),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "audit_event_id": r["audit_event_id"],
            "document_id": r["document_id"],
            "event_type": r["event_type"],
            "actor": r["actor"],
            "payload": json.loads(r["payload_json"]),
            "rule_version": r["rule_version"],
            "model_version": r["model_version"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]
