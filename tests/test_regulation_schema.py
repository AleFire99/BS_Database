"""Deck regulation tables and the card_format_legality view (#231, ADR 0017)."""

import sqlite3
from collections.abc import Iterator

import pytest

from bs_database.schema import load_schema_sql


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    connection.executescript(load_schema_sql())
    connection.execute("INSERT INTO card_types (id, code, name) VALUES (1, 'spirit', 'Spirit')")
    connection.execute("INSERT INTO product_types (id, code, name) VALUES (1, 'booster', 'B')")
    connection.execute(
        "INSERT INTO products (id, code, name_jp, product_type_id) VALUES (1, 'P1', 'P1', 1)"
    )
    yield connection
    connection.close()


def _card(conn: sqlite3.Connection, card_id: int, key: str, icon: str | None) -> None:
    conn.execute(
        "INSERT INTO cards (id, card_type_id, cost, name_jp, deck_name_key) VALUES (?, 1, 1, ?, ?)",
        (card_id, key, key),
    )
    conn.execute(
        "INSERT INTO card_numbers (id, number, card_id) VALUES (?, ?, ?)",
        (card_id, f"N-{card_id}", card_id),
    )
    conn.execute(
        "INSERT INTO printings (card_number_id, product_id, block_icon) VALUES (?, 1, ?)",
        (card_id, icon),
    )


def _regulate(
    conn: sqlite3.Connection, key: str, fmt: int, status: str, copies: int | None, source: str
) -> None:
    conn.execute(
        "INSERT INTO card_regulations (deck_name_key, format_id, status, max_copies, source)"
        " VALUES (?, ?, ?, ?, ?)",
        (key, fmt, status, copies, source),
    )


def test_formats_and_deck_rules_are_seeded(conn: sqlite3.Connection) -> None:
    assert conn.execute("SELECT id, code, name_jp FROM formats ORDER BY id").fetchall() == [
        (1, "standard", "スタンダード"),
        (2, "eternal", "エターナル"),
    ]
    assert conn.execute("SELECT * FROM deck_rules ORDER BY format_id").fetchall() == [
        (1, 40, None, 3),
        (2, 40, None, 3),
    ]
    assert conn.execute("SELECT count(*) FROM card_regulations").fetchone() == (0,)


def test_regulation_checks(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        _regulate(conn, "x", 1, "weird", None, "type_mark")
    with pytest.raises(sqlite3.IntegrityError):
        _regulate(conn, "x", 1, "banned", 0, "official")
    _regulate(conn, "x", 1, "banned", 0, "type_mark")
    with pytest.raises(sqlite3.IntegrityError):
        _regulate(conn, "x", 1, "banned", 0, "type_mark")


def test_view_legality(conn: sqlite3.Connection) -> None:
    _card(conn, 1, "plain-letter", "A")
    _card(conn, 2, "plain-number", "5")
    _card(conn, 3, "banned", "A")
    _card(conn, 4, "limited", "B")
    _card(conn, 5, "unlimited-text", "A")
    _card(conn, 6, "mark-beats-text", "A")
    _card(conn, 7, "no-icon", None)
    _regulate(conn, "banned", 1, "banned", 0, "type_mark")
    _regulate(conn, "banned", 2, "banned", 0, "type_mark")
    _regulate(conn, "limited", 1, "limited", 1, "type_mark")
    _regulate(conn, "unlimited-text", 1, "unlimited", None, "card_text")
    _regulate(conn, "mark-beats-text", 1, "limited", 1, "type_mark")
    _regulate(conn, "mark-beats-text", 1, "unlimited", None, "card_text")
    _regulate(conn, "mark-beats-text", 2, "limited", 2, "card_text")
    rows = {
        (c, f): (legal, copies)
        for c, f, legal, copies in conn.execute(
            "SELECT card_id, format_code, legal, max_copies FROM card_format_legality"
        )
    }
    assert len(rows) == 14
    assert rows[1, "standard"] == (1, 3)
    assert rows[1, "eternal"] == (1, 3)
    assert rows[2, "standard"] == (0, 3)  # number icon only: not in Standard
    assert rows[2, "eternal"] == (1, 3)
    assert rows[3, "standard"] == (0, 0)
    assert rows[3, "eternal"] == (0, 0)
    assert rows[4, "standard"] == (1, 1)
    assert rows[4, "eternal"] == (1, 3)
    assert rows[5, "standard"] == (1, None)
    assert rows[6, "standard"] == (1, 1)  # type_mark beats card_text
    assert rows[6, "eternal"] == (1, 2)
    assert rows[7, "standard"] == (0, 3)
