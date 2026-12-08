"""Read a deck file (TOML) into a ``Deck`` (#234)."""

import tomllib
from pathlib import Path

from bs_database.deck.model import FORMATS, Deck


class DeckError(Exception):
    """The deck file cannot be read or is malformed."""


def parse_deck(text: str) -> Deck:
    """Parse deck TOML text; raise ``DeckError`` with a clear message."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise DeckError(f"invalid TOML: {exc}") from exc
    fmt = data.get("format")
    if not isinstance(fmt, str) or fmt not in FORMATS:
        raise DeckError(f"'format' must be one of {', '.join(FORMATS)} (got {fmt!r})")
    table = data.get("cards")
    if not isinstance(table, dict):
        raise DeckError("missing [cards] table (card number = count)")
    cards: dict[str, int] = {}
    for raw, count in table.items():
        number = raw.strip()
        if not number:
            raise DeckError("empty card number in [cards]")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise DeckError(f"count of {number!r} must be a positive integer (got {count!r})")
        cards[number] = cards.get(number, 0) + count
    return Deck(format=fmt, cards=cards)


def load_deck(path: Path) -> Deck:
    """Read and parse a deck file."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise DeckError(f"cannot read {path}: not UTF-8 text ({exc.reason})") from exc
    except OSError as exc:
        raise DeckError(f"cannot read {path}: {exc.strerror or exc}") from exc
    return parse_deck(text)
