"""
database.py
-----------
Tiny SQLite layer for persisting quiz attempts.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "factin.db"


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                username    TEXT    NOT NULL DEFAULT 'Anonymous',
                score       INTEGER NOT NULL,
                total       INTEGER NOT NULL,
                percentage  REAL    NOT NULL,
                taken_at    TEXT    NOT NULL
            )
        """)


def save_score(username: str, score: int, total: int) -> int:
    pct = round((score / total) * 100, 2) if total else 0.0
    with get_conn() as c:
        cur = c.execute(
            "INSERT INTO scores (username, score, total, percentage, taken_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (username or "Anonymous", score, total, pct, datetime.utcnow().isoformat()),
        )
        return cur.lastrowid


def recent_scores(limit: int = 5):
    with get_conn() as c:
        rows = c.execute(
            "SELECT username, score, total, percentage, taken_at "
            "FROM scores ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
