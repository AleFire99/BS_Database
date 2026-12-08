"""Deck loading and validation (#234)."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from deck_support import DECKS, build_deck_db

from bs_database.deck import Deck, DeckError, SchemaTooOld, load_deck, parse_deck, validate_deck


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


def _add(
    conn: sqlite3.Connection,
    number: str,
    key: str,
) -> None:
    cid = conn.execute("SELECT max(id) + 1 FROM cards").fetchone()[0]
    conn.execute(
        "INSERT INTO cards (id, card_type_id, cost, name_jp, deck_name_key) VALUES (?, 1, 1, ?, ?)",
        (cid, key, key),
    )
    conn.execute("INSERT INTO card_numbers (number, card_id) VALUES (?, ?)", (number, cid))


def test_minimum_limit_across_cards_of_one_key(conn: sqlite3.Connection) -> None:
    _add(conn, "LIM-2", "limited")  # same key as LIM-1 (limit 1); its own default would be 3
    result = validate_deck(conn, Deck("eternal", {"LIM-1": 1, "LIM-2": 1}))
    assert [v.code for v in result.violations] == ["too_few_cards", "too_many_copies"]
    assert "at most 1" in result.violations[1].message


def test_unlimited_allows_more_than_three(conn: sqlite3.Connection) -> None:
    result = validate_deck(conn, Deck("eternal", {"UNL-1": 45}))
    assert result.violations == []


def test_copies_sum_across_numbers_of_one_name(conn: sqlite3.Connection) -> None:
    _add(conn, "F-01R", "filler1")  # a remake with the same name
    result = validate_deck(conn, Deck("eternal", {"F-01": 2, "F-01R": 2, "UNL-1": 40}))
    (v,) = result.violations
    assert v.code == "too_many_copies" and v.numbers == ["F-01", "F-01R"]


def test_numbered_names_are_separate(conn: sqlite3.Connection) -> None:
    _add(conn, "F-01B", "filler1 ［2］")
    result = validate_deck(conn, Deck("eternal", {"F-01": 3, "F-01B": 3, "UNL-1": 40}))
    assert result.violations == []


def test_flip_pair_listed_by_both_faces_counts_two(conn: sqlite3.Connection) -> None:
    both = validate_deck(conn, Deck("eternal", {"FLIP-A": 1, "FLIP-B": 1, "UNL-1": 40}))
    one = validate_deck(conn, Deck("eternal", {"FLIP-A": 1, "UNL-1": 40}))
    assert both.total == one.total + 1


def test_loader_directory_and_non_utf8(tmp_path: Path) -> None:
    with pytest.raises(DeckError, match="cannot read"):
        load_deck(tmp_path)
    bad = tmp_path / "latin.toml"
    bad.write_bytes(b'format = "eternal"\n# \xe9\xff\n')
    with pytest.raises(DeckError, match="not UTF-8"):
        load_deck(bad)
