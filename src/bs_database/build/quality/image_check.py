"""The image link check report (#208) as a temporary table for the dead-URL rule (#209).

``bsdb images check`` writes ``check.json``; the build loads its results into ``temp.image_check``
so rule Q043 can join them to ``printing_images``. The table is temporary: it is not in
``schema.sql`` and never reaches the database file. Without a report it exists and is empty.
"""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TABLE = "temp.image_check"


class ImageCheckError(ValueError):
    """The check report cannot be read."""


@dataclass(frozen=True, slots=True)
class ImageCheckInfo:
    """Which report was used (for the build report)."""

    path: str
    checked_at: str | None
    results: int


def ensure_table(conn: sqlite3.Connection) -> None:
    """Create the empty temporary table when it is not there yet."""
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS image_check (url TEXT PRIMARY KEY, outcome TEXT)")


def load_image_check(conn: sqlite3.Connection, path: Path) -> ImageCheckInfo:
    """Load the ``results`` of the report at ``path`` into the temporary table."""
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
        rows = [(str(r["url"]), str(r["outcome"])) for r in data["results"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ImageCheckError(f"cannot read the image check report {path}: {exc}") from exc
    ensure_table(conn)
    conn.executemany("INSERT OR REPLACE INTO temp.image_check (url, outcome) VALUES (?, ?)", rows)
    checked_at = data.get("checked_at")
    return ImageCheckInfo(str(path), checked_at if isinstance(checked_at, str) else None, len(rows))
