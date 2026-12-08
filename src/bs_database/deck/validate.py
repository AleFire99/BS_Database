"""Check a deck against the deck rules stored in the database (#234, ADR 0017).

Copies are counted per ``cards.deck_name_key``, so both faces of a flip card (ADR 0014) and every
number of one name are one card. Legality and limits come from the ``card_format_legality`` view.
"""

import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from bs_database.deck.model import (
    BANNED,
    CONTRACT_KINDS,
    NOT_IN_FORMAT,
    TOO_FEW_CARDS,
    TOO_MANY_CARDS,
    TOO_MANY_COPIES,
    UNKNOWN_NUMBER,
    Deck,
    ValidationResult,
    Violation,
)

CONTRACT_CLASS_JP = "契約"


class NoDeckRules(Exception):
    """The database has no ``deck_rules`` row for the deck's format."""


class SchemaTooOld(Exception):
    """The database has no ``card_format_legality`` view."""


@dataclass
class _Group:
    """The listed numbers of one deck name key."""

    key: str
    numbers: list[str]
    count: int = 0
    max_copies: int | None = None  # None = unlimited
    banned: bool = False
    illegal: bool = False
    contract: bool = False


def has_legality_view(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'view' AND name = 'card_format_legality'"
    ).fetchone()
    return row is not None


def _label(group: _Group) -> str:
    return f"{group.key} ({', '.join(group.numbers)})"


def validate_deck(conn: sqlite3.Connection, deck: Deck) -> ValidationResult:
    """Validate ``deck``; the violations are in a fixed order (see ``model``)."""
    if not has_legality_view(conn):
        raise SchemaTooOld("the database has no card_format_legality view (needs schema >= 1.1.0)")
    rules = conn.execute(
        "SELECT d.min_cards, d.max_cards FROM deck_rules d JOIN formats f ON f.id = d.format_id"
        " WHERE f.code = ?",
        (deck.format,),
    ).fetchone()
    if rules is None:
        raise NoDeckRules(f"the database has no deck rules for format {deck.format!r}")
    min_cards, max_cards = rules

    violations: list[Violation] = []
    unknown: list[str] = []
    groups: dict[str, _Group] = {}
    total = 0
    for number, count in deck.cards.items():
        row = conn.execute(
            "SELECT COALESCE(c.deck_name_key, c.name_jp), c.card_class_jp,"
            " l.legal, l.max_copies"
            " FROM card_numbers n JOIN cards c ON c.id = n.card_id"
            " JOIN card_format_legality l ON l.card_id = c.id AND l.format_code = ?"
            " WHERE n.number = ?",
            (deck.format, number),
        ).fetchone()
        if row is None:
            unknown.append(number)
            continue
        key, card_class, legal, max_copies = row
        group = groups.setdefault(key, _Group(key=key, numbers=[]))
        group.numbers.append(number)
        group.count += count
        total += count
        if max_copies is not None:
            group.max_copies = (
                max_copies if group.max_copies is None else min(group.max_copies, max_copies)
            )
        if max_copies == 0:
            group.banned = True
        elif not legal:
            group.illegal = True
        if card_class == CONTRACT_CLASS_JP:
            group.contract = True

    if unknown:
        violations.append(
            Violation(
                UNKNOWN_NUMBER,
                f"unknown card number(s): {', '.join(unknown)}",
                unknown,
            )
        )
    if total < min_cards:
        violations.append(
            Violation(TOO_FEW_CARDS, f"the deck has {total} cards; at least {min_cards} needed")
        )
    if max_cards is not None and total > max_cards:
        violations.append(
            Violation(TOO_MANY_CARDS, f"the deck has {total} cards; at most {max_cards} allowed")
        )
    ordered = list(groups.values())
    for group in ordered:
        if group.banned:
            violations.append(
                Violation(BANNED, f"banned card: {_label(group)}", list(group.numbers))
            )
    for group in ordered:
        if group.illegal and not group.banned:
            violations.append(
                Violation(
                    NOT_IN_FORMAT,
                    f"not legal in {deck.format} (no letter block icon): {_label(group)}",
                    list(group.numbers),
                )
            )
    for group in ordered:
        if group.banned or group.max_copies is None or group.count <= group.max_copies:
            continue
        violations.append(
            Violation(
                TOO_MANY_COPIES,
                f"{group.count} copies of {_label(group)}; at most {group.max_copies} allowed",
                list(group.numbers),
            )
        )
    if deck.format == "eternal":
        contracts: dict[str, list[str]] = defaultdict(list)
        for group in ordered:
            if group.contract:
                contracts[group.key] = list(group.numbers)
        if len(contracts) > 1:
            violations.append(
                Violation(
                    CONTRACT_KINDS,
                    "more than one kind of Contract card (Eternal allows one): "
                    + ", ".join(contracts),
                    [n for ns in contracts.values() for n in ns],
                )
            )
    return ValidationResult(format=deck.format, total=total, violations=violations)
