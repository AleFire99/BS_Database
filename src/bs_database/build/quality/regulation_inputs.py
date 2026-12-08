"""The per-card regulation facts of the build (#233) as a temporary table for rules Q044 to Q056.

``build.regulations`` writes one row per card and source before it aggregates them per deck name
key into ``card_regulations``. The table is temporary: it is not in ``schema.sql`` and never
reaches the database file. Without a build step it exists and is empty.
"""

import sqlite3

TABLE = "temp.regulation_inputs"


def ensure_table(conn: sqlite3.Connection) -> None:
    """Create the empty temporary table when it is not there yet."""
    conn.execute(
        "CREATE TEMP TABLE IF NOT EXISTS regulation_inputs (card_id INTEGER NOT NULL,"
        " deck_name_key TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL,"
        " max_copies INTEGER, PRIMARY KEY (card_id, source))"
    )
