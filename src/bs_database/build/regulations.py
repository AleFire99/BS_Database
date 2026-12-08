"""Deck regulations of every card in both formats (#233, ADR 0017).

The normalized entries carry ``banned`` (type mark ``禁止カード``), ``deck_limit`` (type mark
``制限カード<n>``) and ``text_deck_limit`` (a limit stated in the effect text). One list applies to
both formats, so every fact becomes a row for each format. Cards that share a ``deck_name_key``
(errata, remakes, the two faces of a flip card) are counted together: per key, format and source
the most restrictive value wins (banned, then the smaller limit, then unlimited). Disagreements
between such cards are not hidden: rules Q044 and Q045 report them.
"""

import sqlite3
from dataclasses import dataclass

from bs_database.build.grouping import CardGroup
from bs_database.build.quality.regulation_inputs import ensure_table

SOURCE_MARK = "type_mark"
SOURCE_TEXT = "card_text"
BANNED = "banned"
LIMITED = "limited"
UNLIMITED = "unlimited"
_INFINITE = 10**9


@dataclass(frozen=True, slots=True)
class Regulation:
    """One regulation fact of a card: ``max_copies`` is ``None`` for unlimited, 0 for banned."""

    status: str
    max_copies: int | None

    @property
    def strictness(self) -> int:
        """Smaller is more restrictive."""
        return _INFINITE if self.max_copies is None else self.max_copies


def card_regulations(entry: dict[str, object]) -> dict[str, Regulation]:
    """The facts of one normalized entry by source; missing fields (older data) mean none."""
    found: dict[str, Regulation] = {}
    gameplay = entry["gameplay"]
    assert isinstance(gameplay, dict)
    if entry.get("banned"):
        found[SOURCE_MARK] = Regulation(BANNED, 0)
    elif gameplay.get("deck_limit") is not None:
        found[SOURCE_MARK] = Regulation(LIMITED, int(gameplay["deck_limit"]))
    text = entry.get("text_deck_limit")
    if isinstance(text, dict):
        found[SOURCE_TEXT] = Regulation(str(text["status"]), text.get("max_copies"))
    return found


def _most_restrictive(facts: list[Regulation]) -> Regulation:
    return min(facts, key=lambda r: (r.strictness, r.status))


def load_regulations(
    conn: sqlite3.Connection, groups: list[CardGroup], by_group: dict[str, int]
) -> None:
    """Fill ``card_regulations``; needs ``cards``, flip faces and ``card_source_pages`` loaded."""
    ensure_table(conn)
    inputs: list[tuple[int, str, str, str, int | None]] = []
    keys = dict(conn.execute("SELECT id, deck_name_key FROM cards"))
    for group in groups:
        card_id = by_group[group.key]
        for source, fact in card_regulations(group.first.entry).items():
            inputs.append((card_id, keys[card_id], source, fact.status, fact.max_copies))
    conn.executemany("INSERT INTO temp.regulation_inputs VALUES (?, ?, ?, ?, ?)", inputs)
    as_of = {
        key: day
        for key, day in conn.execute(
            "SELECT c.deck_name_key, max(substr(p.fetched_at, 1, 10)) FROM cards c"
            " JOIN card_source_pages l ON l.card_id = c.id"
            " JOIN source_pages p ON p.id = l.source_page_id GROUP BY c.deck_name_key"
        )
    }
    merged: dict[tuple[str, str], list[Regulation]] = {}
    for _, key, source, status, copies in inputs:
        merged.setdefault((key, source), []).append(Regulation(status, copies))
    formats = [r[0] for r in conn.execute("SELECT id FROM formats ORDER BY id")]
    rows: list[tuple[object, ...]] = []
    for (key, source), facts in sorted(merged.items()):
        chosen = _most_restrictive(facts)
        for format_id in formats:
            rows.append(
                (
                    len(rows) + 1,
                    key,
                    format_id,
                    chosen.status,
                    chosen.max_copies,
                    source,
                    as_of.get(key),
                )
            )
    conn.executemany(
        "INSERT INTO card_regulations (id, deck_name_key, format_id, status, max_copies, source,"
        " as_of) VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
