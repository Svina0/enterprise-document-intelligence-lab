import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "doc_intel_local.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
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
        conn.commit()
