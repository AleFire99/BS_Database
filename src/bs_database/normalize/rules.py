"""Pure mapping rules (#93, ADR 0008). Every mapping goes through ``Glossary.lookup``.

Each rule takes the glossary and an :class:`UnmappedCollector` and returns records; a miss
is reported to the collector and never raises. Whether a miss is an error or a warning is
decided by the kind (see :attr:`UnmappedTerm.closed`).
"""

import re

from bs_database.glossary import Entry, FamilyEntry, Glossary
from bs_database.normalize.records import (
    SOURCE_MANUAL,
    STATUS_PENDING,
    STATUS_REVIEWED,
    CodedTerm,
    FamilyRecord,
    KeywordRecord,
    SymbolCountRecord,
    UnmappedCollector,
)
from bs_database.parsers.card_models import Keyword, SymbolCount

DEFAULT_VARIANT = "normal"


def closed_code(
    glossary: Glossary, kind: str, jp: str, number: str, unmapped: UnmappedCollector
) -> str | None:
    """Code of ``jp`` in the closed ``kind``, or ``None`` after reporting the miss."""
    entry = glossary.lookup(kind, jp)
    if entry is None:
        unmapped.add(kind, jp, number)
        return None
    return entry.code


def closed_en(
    glossary: Glossary, kind: str, jp: str | None, number: str, unmapped: UnmappedCollector
) -> str | None:
    """English of ``jp`` in the closed ``kind``; ``None`` stays ``None``, a miss is reported.

    The English comes from the curated glossary (source ``manual``, status ``reviewed``,
    ADR 0012 amendment), so it has no provenance fields of its own.
    """
    if jp is None:
        return None
    entry = glossary.lookup(kind, jp)
    if entry is None:
        unmapped.add(kind, jp, number)
        return None
    return entry.en or None


def map_colors(
    glossary: Glossary, colors: tuple[str, ...], number: str, unmapped: UnmappedCollector
) -> tuple[CodedTerm, ...]:
    """Colour glyphs to :class:`CodedTerm` in source order."""
    return tuple(CodedTerm(c, closed_code(glossary, "colors", c, number, unmapped)) for c in colors)


def map_symbols(
    glossary: Glossary,
    symbols: tuple[SymbolCount, ...],
    number: str,
    unmapped: UnmappedCollector,
) -> tuple[SymbolCountRecord, ...]:
    """Symbol glyphs with counts to records carrying the symbol code."""
    return tuple(
        SymbolCountRecord(
            s.symbol,
            closed_code(glossary, "symbols", s.symbol, number, unmapped),
            s.count,
            s.variant,
            s.color,
        )
        for s in symbols
    )


def rarity_code(
    glossary: Glossary, rarity: str | None, number: str, unmapped: UnmappedCollector
) -> str | None:
    """Rarity code; ``None`` stays ``None``, a value missing from the glossary is reported."""
    if rarity is None:
        return None
    return closed_code(glossary, "rarities", rarity, number, unmapped)


def variant_code(glossary: Glossary, note: str | None) -> tuple[str | None, str]:
    """``(variant_jp, variant_code)`` from a printing note.

    A note that is not a known variant means ``normal`` and is never unmapped (ADR 0008, D5).
    """
    if note is not None:
        entry = glossary.lookup("variants", note)
        if entry is not None:
            return note, entry.code
    return None, DEFAULT_VARIANT


def product_type_code(
    glossary: Glossary, product_name: str, product_code: str | None = None
) -> str | None:
    """Product type: a title marker, else the longest code prefix, else the longest name keyword.

    A collab starter such as ``SD54`` stays ``collab`` because its title carries the marker
    (ADR 0008, D6). The name keywords (D10) only apply when the product code gives nothing.
    No rule matching gives ``None``.
    """
    for entry in glossary.entries["product_types"]:
        if entry.jp and entry.jp in product_name:
            return entry.code
    by_code = glossary.product_type_for_code(product_code)
    if by_code is not None:
        return by_code
    return glossary.product_type_for_name(product_name)


def merge_family_tokens(glossary: Glossary, tokens: tuple[str, ...]) -> tuple[str, ...]:
    """Re-join adjacent tokens whose ``・``-joined form is a ``no_split`` glossary family.

    The parser splits on ``・``. Tokens are stripped of surrounding whitespace (``衣装 `` and
    ``衣装`` are the same family) and empty ones dropped. Order is source order and duplicates
    are removed.
    """
    tokens = tuple(t for token in tokens if (t := token.strip()))
    merged: list[str] = []
    i = 0
    while i < len(tokens):
        joined = _longest_no_split(glossary, tokens, i)
        if joined is None:
            merged.append(tokens[i])
            i += 1
        else:
            text, size = joined
            merged.append(text)
            i += size
    return tuple(dict.fromkeys(merged))


def _longest_no_split(
    glossary: Glossary, tokens: tuple[str, ...], start: int
) -> tuple[str, int] | None:
    for size in range(len(tokens) - start, 1, -1):
        text = "・".join(tokens[start : start + size])
        entry = glossary.lookup("families", text)
        if isinstance(entry, FamilyEntry) and entry.no_split:
            return text, size
    return None


def _report_miss(
    unmapped: UnmappedCollector, kind: str, jp: str, number: str, entry: Entry | None
) -> None:
    """No row is unmapped; a row without a code is uncurated; otherwise nothing."""
    if entry is None:
        unmapped.add(kind, jp, number)
    elif not entry.code:
        unmapped.add_uncurated(kind, jp, number)


def map_families(
    glossary: Glossary, tokens: tuple[str, ...], number: str, unmapped: UnmappedCollector
) -> tuple[FamilyRecord, ...]:
    """Family tokens to records.

    A family with no glossary row is an unmapped warning; a row with an empty code is
    uncurated (reported apart, not a warning).

    An English name from the glossary is curated by the owner: source ``manual``, status
    ``reviewed``. Without one the name is ``None`` and pending.
    """
    records: list[FamilyRecord] = []
    for jp in merge_family_tokens(glossary, tokens):
        entry = glossary.lookup("families", jp)
        code = entry.code if entry is not None and entry.code else None
        _report_miss(unmapped, "families", jp, number, entry)
        en = entry.en if entry is not None and entry.en else None
        if en is None:
            records.append(FamilyRecord(jp, code, None, None, STATUS_PENDING))
        else:
            records.append(FamilyRecord(jp, code, en, SOURCE_MANUAL, STATUS_REVIEWED))
    return tuple(records)


def map_keywords(
    glossary: Glossary, keywords: tuple[Keyword, ...], number: str, unmapped: UnmappedCollector
) -> tuple[KeywordRecord, ...]:
    """Keyword tokens to records; no code gives ``None`` (unmapped or uncurated, see above).

    The name is stripped of surrounding whitespace.
    """
    records: list[KeywordRecord] = []
    for k in keywords:
        name = k.name.strip()
        entry = glossary.lookup("keywords", name)
        code = entry.code if entry is not None and entry.code else None
        _report_miss(unmapped, "keywords", name, number, entry)
        records.append(KeywordRecord(k.bracket, name, code, k.parameter))
    return tuple(records)


_HEADER_TOKEN = re.compile(
    r"(?P<lv>Lv\d+(?:[-－〜～]\d+|(?:[・～]Lv\d+)*))|(?P<timing>『[^』]*』)|【(?P<kw>[^】]*)】"
    r"|(?P<angle>《[^》]*》|〔[^〕]*〕)|(?P<word>フラッシュ|メイン)|(?P<colon>：)|(?P<space>\s+)|(?P<bad>.)",
    re.DOTALL,
)
_DIGITS = re.compile(r"\d+")


def _compose_header(glossary: Glossary, header: str) -> tuple[str | None, str | None]:
    """``(english, None)`` when ``header`` composes, else ``(None, residue of the first stop)``.

    The residue groups the headers that fail alike: ``《…》`` and ``〔…〕`` for any such span,
    ``【name：…】`` for a parameter that is not digits, otherwise the offending token.
    """
    parts: list[str] = []
    for m in _HEADER_TOKEN.finditer(header):
        kind, token = m.lastgroup, m.group()
        if kind == "lv":
            parts.append(token)
        elif kind == "timing":
            entry = glossary.lookup("timings", token)
            if entry is None or not entry.en:
                return None, token
            parts.append(entry.en)
        elif kind == "kw":
            name, colon, parameter = m.group("kw").partition("：")
            entry = glossary.lookup("keywords", name)
            if entry is None or not entry.en:
                return None, token
            if colon and not _DIGITS.fullmatch(parameter):
                return None, f"【{name}：…】"
            parts.append(f"【{entry.en}{': ' + parameter if parameter else ''}】")
        elif kind == "word":
            entry = glossary.lookup("keywords", token)
            if entry is None or not entry.en:
                return None, token
            parts.append(entry.en)
        elif kind == "colon":
            if parts:
                parts[-1] += ":"
            else:
                parts.append(":")
        elif kind == "angle":
            return None, f"{token[0]}…{'》' if token[0] == '《' else '〕'}"
        elif kind == "bad":
            return None, token
    text = " ".join(parts)
    return (text, None) if text else (None, None)


def compose_header(glossary: Glossary, header: str | None) -> str | None:
    """English of an effect header built from the glossaries, or ``None``.

    Tokens keep their source order and are joined by one space: ``Lv1・Lv2`` and ``Lv1-2``
    verbatim, a ``『timing』`` from ``timings``, ``【keyword】`` or ``【keyword：N】`` (digits
    only) from ``keywords`` as ``【En: N】``, the words ``フラッシュ`` and ``メイン`` from
    ``keywords``, and ``：`` as ``:`` glued to the previous token. Any other token
    (``《…》``, ``〔…〕``, a non-numeric parameter, an unknown keyword, loose text) gives
    ``None``, never an error.
    """
    if not header:
        return None
    return _compose_header(glossary, header)[0]


def header_residue(glossary: Glossary, header: str | None) -> str | None:
    """Why ``header`` does not compose (see ``_compose_header``), ``None`` when it composes."""
    if not header:
        return None
    return _compose_header(glossary, header)[1]
