import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "doc_intel_local.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                document_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                document_type TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                validation_json TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reviews (
                review_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                status TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                original_values_json TEXT NOT NULL,
                corrected_values_json TEXT,
                reviewer_id TEXT,
                decision_reason TEXT,
                decided_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents (document_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                audit_event_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                model_version TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_events (
                trace_id TEXT NOT NULL,
                endpoint TEXT NOT NULL,
                method TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def prune_old_records(max_docs: int | None = None, max_events: int = 1000) -> int:
    """
    Keep public demo SQLite storage bounded by pruning oldest documents (FK-safe)
    and oldest audit/telemetry rows beyond configured caps.
    """
    if max_docs is None:
        raw = os.getenv("MAX_DEMO_DOCUMENTS", "200")
        try:
            max_docs = max(1, int(raw))
        except ValueError:
            max_docs = 200

    init_db()
    conn = get_connection()
    pruned = 0
    try:
        old_rows = conn.execute(
            "SELECT document_id FROM documents ORDER BY created_at DESC LIMIT -1 OFFSET ?",
            (max_docs,),
        ).fetchall()
        old_ids = [r["document_id"] for r in old_rows]
        if old_ids:
            placeholders = ",".join("?" for _ in old_ids)
            conn.execute(f"DELETE FROM reviews WHERE document_id IN ({placeholders})", old_ids)
            conn.execute(f"DELETE FROM documents WHERE document_id IN ({placeholders})", old_ids)
            pruned = len(old_ids)

        conn.execute(
            """
            DELETE FROM audit_events
            WHERE rowid NOT IN (SELECT rowid FROM audit_events ORDER BY created_at DESC LIMIT ?)
            """,
            (max_events,),
        )
        conn.execute(
            """
            DELETE FROM telemetry_events
            WHERE rowid NOT IN (SELECT rowid FROM telemetry_events ORDER BY created_at DESC LIMIT ?)
            """,
            (max_events,),
        )
        conn.commit()
    finally:
        conn.close()
    return pruned


def clear_all_tables() -> None:
    """FK-safe table reset for deterministic Windows/Linux test isolation without file-lock races."""
    init_db()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM reviews")
        conn.execute("DELETE FROM documents")
        conn.execute("DELETE FROM audit_events")
        conn.execute("DELETE FROM telemetry_events")
        conn.commit()
    finally:
        conn.close()
