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
