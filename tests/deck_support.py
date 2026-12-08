"""A tiny database from ``schema.sql`` with hand-inserted rows for the deck tests (#234)."""

import sqlite3
from pathlib import Path

from bs_database.schema import load_schema_sql

DECKS = Path(__file__).parent / "fixtures" / "decks"


def build_deck_db(path: Path | None = None) -> sqlite3.Connection:
    """Cards: F-01..F-13 (default 3), LIM-1 (limit 1), UNL-1 (unlimited), BAN-1 (banned),
    NUM-1 (numbered icon, Eternal only), a flip pair FLIP-A/FLIP-B, contracts CON-1..CON-4."""
    conn = sqlite3.connect(path or ":memory:")
    conn.executescript(load_schema_sql())
    conn.execute("INSERT INTO card_types (id, code, name) VALUES (1, 'spirit', 'Spirit')")
    conn.execute("INSERT INTO product_types (id, code, name) VALUES (1, 'booster', 'B')")
    conn.execute(
        "INSERT INTO products (id, code, name_jp, product_type_id) VALUES (1, 'P1', 'P1', 1)"
    )
    rows: list[tuple[str, str, str, str | None]] = []  # number, key, icon, class
    rows += [(f"F-{i:02d}", f"filler{i}", "A", None) for i in range(1, 14)]
    rows += [
        ("LIM-1", "limited", "A", None),
        ("UNL-1", "unlimited", "A", None),
        ("BAN-1", "banned", "A", None),
        ("NUM-1", "numbered", "3", None),
        ("CON-1", "contract1", "A", "契約"),
        ("CON-2", "contract2", "A", "契約"),
        ("CON-3", "contract3", "A", "契約"),
        ("CON-4", "contract4", "A", "契約"),
    ]
    for card_id, (number, key, icon, card_class) in enumerate(rows, start=1):
        _card(conn, card_id, number, key, icon, card_class)
    # a flip card: one card per face, one shared key
    flip_key = "表／裏"
    first = len(rows) + 1
    _card(conn, first, "FLIP-A", flip_key, "A", None)
    _card(conn, first + 1, "FLIP-B", flip_key, "A", None)
    conn.execute(
        "INSERT INTO card_faces (front_number_id, back_number_id) VALUES (?, ?)", (first, first + 1)
    )
    for key, fmt, status, copies in [
        ("limited", 1, "limited", 1),
        ("limited", 2, "limited", 1),
        ("unlimited", 1, "unlimited", None),
        ("unlimited", 2, "unlimited", None),
        ("banned", 1, "banned", 0),
        ("banned", 2, "banned", 0),
    ]:
        conn.execute(
            "INSERT INTO card_regulations (deck_name_key, format_id, status, max_copies, source)"
            " VALUES (?, ?, ?, ?, 'type_mark')",
            (key, fmt, status, copies),
        )
    conn.commit()
    return conn


def _card(
    conn: sqlite3.Connection,
    card_id: int,
    number: str,
    key: str,
    icon: str,
    card_class: str | None,
) -> None:
    conn.execute(
        "INSERT INTO cards (id, card_type_id, cost, name_jp, deck_name_key, card_class_jp)"
        " VALUES (?, 1, 1, ?, ?, ?)",
        (card_id, key, key, card_class),
    )
    conn.execute(
        "INSERT INTO card_numbers (id, number, card_id) VALUES (?, ?, ?)",
        (card_id, number, card_id),
    )
    conn.execute(
        "INSERT INTO printings (card_number_id, product_id, block_icon) VALUES (?, 1, ?)",
        (card_id, icon),
    )
