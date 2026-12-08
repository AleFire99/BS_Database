"""Deck-regulation facts read from a card (#232, ADR 0017).

Pure functions, no I/O. ``banned`` comes from the type mark; ``text_deck_limit`` from the
Japanese effect texts that state the card's own copy limit.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

BANNED_MARK = "禁止カード"
STATUS_UNLIMITED = "unlimited"
STATUS_LIMITED = "limited"
STATUS_BANNED = "banned"

_KANJI = {"〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_COUNT = r"(?P<n>[0-9０-９]+|[〇一二三四五六七八九十百]+)"
_TAIL = r"入れ(?:る\s*こと\s*が\s*でき(?:る|ます)|られ(?:る|ます))"
_UNLIMITED = re.compile(rf"デッキに、?何枚でも、?{_TAIL}")
_EXCLUDED = re.compile(r"このカードはデッキに入れられ(?:ない|ません)")
_LIMITED = re.compile(rf"デッキに、?{_COUNT}枚(?:まで、?{_TAIL}|しか入れられ(?:ない|ません))")


@dataclass(frozen=True, slots=True)
class TextDeckLimit:
    """A copy limit stated in card text; ``max_copies``: ``None`` unlimited, 0 banned."""

    status: str
    max_copies: int | None


def is_banned(type_mark: str | None) -> bool:
    """True when the type mark is exactly ``禁止カード``."""
    return type_mark == BANNED_MARK


def _number(text: str) -> int | None:
    if text.isdigit():
        return int(unicodedata.normalize("NFKC", text))
    if text == "十":
        return 10
    if all(c in _KANJI for c in text):
        return int("".join(str(_KANJI[c]) for c in text))
    if "十" in text and text.count("十") == 1:
        tens, ones = text.split("十")
        t = _KANJI.get(tens, 1) if tens else 1
        o = _KANJI.get(ones, 0) if ones else 0
        return t * 10 + o
    return None


def parse_text_deck_limit(texts: Iterable[str]) -> TextDeckLimit | None:
    """The copy limit stated by any of ``texts``, or ``None``.

    Matches ``デッキに何枚でも入れることができる``, ``デッキにN枚まで入れることができる`` and
    ``デッキにN枚しか入れられない``; ``このカードはデッキに入れられない`` is ``banned`` (0 copies).
    Effects that only move or search cards (``デッキから…枚``) do not match.
    """
    for text in texts:
        flat = unicodedata.normalize("NFKC", text)
        if _EXCLUDED.search(flat):
            return TextDeckLimit(STATUS_BANNED, 0)
        if _UNLIMITED.search(flat):
            return TextDeckLimit(STATUS_UNLIMITED, None)
        match = _LIMITED.search(flat)
        if match and (n := _number(match["n"])) is not None:
            return TextDeckLimit(STATUS_LIMITED, n)
    return None
