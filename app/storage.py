"""SQLite-хранилище: новости, окна публикации, ошибки."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS news (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    source        TEXT NOT NULL,
    summary       TEXT NOT NULL DEFAULT '',
    image_url     TEXT NOT NULL DEFAULT '',
    published_at  TEXT,
    collected_at  TEXT NOT NULL,
    fingerprint   TEXT,
    status        TEXT NOT NULL DEFAULT 'pending',
    reject_reason TEXT NOT NULL DEFAULT '',
    message_id    INTEGER,
    posted_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_news_status ON news(status);
CREATE INDEX IF NOT EXISTS idx_news_fingerprint ON news(fingerprint);

CREATE TABLE IF NOT EXISTS windows (
    key      TEXT PRIMARY KEY,
    fired_at TEXT
);

CREATE TABLE IF NOT EXISTS errors (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    source  TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, db_path: Path):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- новости ----------

    def url_exists(self, url: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM news WHERE url = ?", (url,)).fetchone()
        return row is not None

    def fingerprint_exists_excluding(self, fingerprint: str, news_id: int) -> bool:
        row = self.conn.execute(
            """
            SELECT 1 FROM news
            WHERE fingerprint = ? AND id != ? AND status IN ('pending', 'published')
            LIMIT 1
            """,
            (fingerprint, news_id),
        ).fetchone()
        return row is not None

    def add_news(
        self,
        *,
        url: str,
        title: str,
        source: str,
        summary: str,
        image_url: str,
        published_at: str | None,
        fingerprint: str,
    ) -> int:
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO news
                (url, title, source, summary, image_url, published_at, collected_at, fingerprint)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (url, title, source, summary, image_url, published_at, now, fingerprint),
        )
        self.conn.commit()
        return cur.lastrowid or 0

    def set_status(self, news_id: int, status: str, reason: str = "") -> None:
        self.conn.execute(
            "UPDATE news SET status = ?, reject_reason = ? WHERE id = ?",
            (status, reason, news_id),
        )
        self.conn.commit()

    def mark_published(self, news_id: int, message_id: int) -> None:
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self.conn.execute(
            "UPDATE news SET status = 'published', message_id = ?, posted_at = ? WHERE id = ?",
            (message_id, now, news_id),
        )
        self.conn.commit()

    def count_news(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]

    def recent_titles(self, limit: int = 400) -> list[str]:
        rows = self.conn.execute(
            """
            SELECT title FROM news
            WHERE status IN ('pending', 'published')
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [row["title"] for row in rows]

    def pending_for_window(self, start_iso: str, end_iso: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT * FROM news
            WHERE status = 'pending'
              AND COALESCE(published_at, collected_at) >= ?
              AND COALESCE(published_at, collected_at) < ?
            ORDER BY COALESCE(published_at, collected_at) ASC
            """,
            (start_iso, end_iso),
        ).fetchall()

    def skip_old_pending(self, before_iso: str) -> int:
        cur = self.conn.execute(
            """
            UPDATE news SET status = 'skipped', reject_reason = 'старше запуска'
            WHERE status = 'pending'
              AND COALESCE(published_at, collected_at) < ?
            """,
            (before_iso,),
        )
        self.conn.commit()
        return cur.rowcount

    # ---------- окна ----------

    def window_fired(self, key: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM windows WHERE key = ?", (key,)).fetchone()
        return row is not None

    def mark_window(self, key: str) -> None:
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self.conn.execute(
            "INSERT OR REPLACE INTO windows (key, fired_at) VALUES (?, ?)", (key, now)
        )
        self.conn.commit()

    # ---------- ошибки ----------

    def log_error(self, message: str, source: str = "") -> None:
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self.conn.execute(
            "INSERT INTO errors (ts, source, message) VALUES (?, ?, ?)",
            (now, source, message),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
