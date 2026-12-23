"""Cache local em SQLite.

Guarda respostas HTTP brutas com data de consulta. Isso permite:
- repetir buscas instantaneamente;
- funcionar offline (com dados marcados como antigos);
- exibir a data da última consulta de cada fonte.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from .host import cache_dir


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Cache:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (cache_dir() / "cache.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS http_cache ("
            " url TEXT PRIMARY KEY, body TEXT NOT NULL, fetched_at TEXT NOT NULL)"
        )
        self._conn.commit()

    def get(self, url: str) -> tuple[str, str] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT body, fetched_at FROM http_cache WHERE url = ?", (url,)
            ).fetchone()
        return (row[0], row[1]) if row else None

    def put(self, url: str, body: str, fetched_at: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO http_cache(url, body, fetched_at) VALUES(?, ?, ?) "
                "ON CONFLICT(url) DO UPDATE SET body = excluded.body, "
                "fetched_at = excluded.fetched_at",
                (url, body, fetched_at or utc_now()),
            )
            self._conn.commit()

    def age_seconds(self, fetched_at: str) -> float:
        try:
            then = datetime.fromisoformat(fetched_at)
        except ValueError:
            return float("inf")
        return (datetime.now(UTC) - then).total_seconds()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
