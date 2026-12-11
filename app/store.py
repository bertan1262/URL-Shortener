import os
import secrets
import sqlite3
import string
from typing import Callable

ALPHABET = string.ascii_letters + string.digits


def generate_code(length: int = 6) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


class LinkStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS links (
                    code TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    clicks INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def create_link(
        self,
        url: str,
        code_gen: Callable[[], str] = generate_code,
        max_attempts: int = 5,
    ) -> str:
        # shortcut: synchronous sqlite3 per request, swap to async pool if write concurrency grows
        with self._connect() as conn:
            for _ in range(max_attempts):
                code = code_gen()
                try:
                    conn.execute("INSERT INTO links (code, url) VALUES (?, ?)", (code, url))
                    return code
                except sqlite3.IntegrityError:
                    continue
        raise RuntimeError("Could not allocate unique short code")

    def get_link(self, code: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT code, url, clicks FROM links WHERE code = ?",
                (code,),
            ).fetchone()
        return dict(row) if row else None

    def increment_clicks(self, code: str) -> dict | None:
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE links SET clicks = clicks + 1 WHERE code = ?",
                (code,),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT code, url, clicks FROM links WHERE code = ?",
                (code,),
            ).fetchone()
        return dict(row) if row else None
