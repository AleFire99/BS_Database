"""Deck loading and validation (#234)."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from deck_support import DECKS, build_deck_db

from bs_database.deck import DeckError, SchemaTooOld, load_deck, parse_deck, validate_deck


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = build_deck_db()
    yield connection
    connection.close()


def codes(conn: sqlite3.Connection, name: str) -> list[str]:
    result = validate_deck(conn, load_deck(DECKS / name))
    return [v.code for v in result.violations]


@pytest.mark.parametrize("name", ["legal_eternal.toml", "legal_standard.toml"])
def test_legal_decks_pass(conn: sqlite3.Connection, name: str) -> None:
    result = validate_deck(conn, load_deck(DECKS / name))
    assert result.legal
    assert result.violations == []


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("unknown_number.toml", "unknown_number"),
        ("too_few_cards.toml", "too_few_cards"),
        ("banned.toml", "banned"),
        ("not_in_format.toml", "not_in_format"),
        ("too_many_copies.toml", "too_many_copies"),
        ("too_many_flip.toml", "too_many_copies"),
        ("contract_kinds.toml", "contract_kinds"),
    ],
)
def test_each_rule_fails_alone(conn: sqlite3.Connection, name: str, code: str) -> None:
    assert codes(conn, name) == [code]


def test_messages_name_cards_and_limits(conn: sqlite3.Connection) -> None:
    v = validate_deck(conn, load_deck(DECKS / "too_many_copies.toml")).violations[0]
    assert v.numbers == ["LIM-1"]
    assert "limited" in v.message and "2 copies" in v.message and "at most 1" in v.message
    v = validate_deck(conn, load_deck(DECKS / "too_few_cards.toml")).violations[0]
    assert "8 cards" in v.message and "40" in v.message
    v = validate_deck(conn, load_deck(DECKS / "banned.toml")).violations[0]
    assert "BAN-1" in v.message


def test_flip_faces_are_one_card(conn: sqlite3.Connection) -> None:
    result = validate_deck(conn, load_deck(DECKS / "too_many_flip.toml"))
    (v,) = result.violations
    assert v.numbers == ["FLIP-A", "FLIP-B"]
    assert "4 copies" in v.message and "at most 3" in v.message
    assert result.total == 39 + 4 + 5


def test_contracts_are_free_in_standard(conn: sqlite3.Connection) -> None:
    assert codes(conn, "contract_standard_ok.toml") == []


def test_banned_card_is_not_also_reported_as_too_many(conn: sqlite3.Connection) -> None:
    deck = parse_deck('format = "eternal"\n[cards]\n"BAN-1" = 3\n')
    assert [v.code for v in validate_deck(conn, deck).violations] == ["too_few_cards", "banned"]


def test_number_whitespace_is_stripped() -> None:
    assert parse_deck('format = "eternal"\n[cards]\n" F-01 " = 2\n').cards == {"F-01": 2}


def test_old_schema_is_refused() -> None:
    old = sqlite3.connect(":memory:")
    with pytest.raises(SchemaTooOld, match="1.1.0"):
        validate_deck(old, parse_deck('format = "eternal"\n[cards]\n'))


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("bad_format.toml", "'format' must be one of"),
        ("zero_count.toml", "positive integer"),
        ("no_cards.toml", r"missing \[cards\]"),
    ],
)
def test_loader_errors(name: str, message: str) -> None:
    with pytest.raises(DeckError, match=message):
        load_deck(DECKS / name)


def test_loader_missing_file() -> None:
    with pytest.raises(DeckError, match="cannot read"):
        load_deck(DECKS / "absent.toml")


def test_loader_bad_toml(tmp_path: Path) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text('format = "eternal"\n[cards\n', encoding="utf-8")
    with pytest.raises(DeckError, match="invalid TOML"):
        load_deck(bad)
