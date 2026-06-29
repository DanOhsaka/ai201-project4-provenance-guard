"""SQLite storage for content records and audit log."""

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "provenance_guard.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS content (
                content_id TEXT PRIMARY KEY,
                creator_id TEXT NOT NULL,
                text TEXT NOT NULL,
                attribution TEXT NOT NULL,
                confidence REAL NOT NULL,
                llm_score REAL NOT NULL,
                stylometry_score REAL NOT NULL,
                label TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'classified',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_id TEXT NOT NULL,
                creator_id TEXT,
                event_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                data TEXT NOT NULL
            );
            """
        )


def save_submission(
    creator_id: str,
    text: str,
    attribution: str,
    confidence: float,
    llm_score: float,
    stylometry_score: float,
    label: str,
) -> str:
    content_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO content
                (content_id, creator_id, text, attribution, confidence,
                 llm_score, stylometry_score, label, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'classified', ?)
            """,
            (
                content_id,
                creator_id,
                text,
                attribution,
                confidence,
                llm_score,
                stylometry_score,
                label,
                now,
            ),
        )

    log_entry = {
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": now,
        "event_type": "classification",
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "stylometry_score": stylometry_score,
        "label": label,
        "status": "classified",
    }
    append_audit_log(content_id, creator_id, "classification", log_entry)
    return content_id


def get_content(content_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM content WHERE content_id = ?", (content_id,)
        ).fetchone()
    return dict(row) if row else None


def update_status(content_id: str, status: str) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE content SET status = ? WHERE content_id = ?",
            (status, content_id),
        )
        return cur.rowcount > 0


def append_audit_log(
    content_id: str,
    creator_id: str | None,
    event_type: str,
    data: dict,
) -> None:
    now = data.get("timestamp", datetime.now(timezone.utc).isoformat())
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO audit_log (content_id, creator_id, event_type, timestamp, data)
            VALUES (?, ?, ?, ?, ?)
            """,
            (content_id, creator_id, event_type, now, json.dumps(data)),
        )


def get_audit_log(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT data FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [json.loads(row["data"]) for row in reversed(rows)]
