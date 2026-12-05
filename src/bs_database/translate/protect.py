"""Term protection around machine translation (#156, ADR 0012): mask, validate, restore.

Pure functions, no engine. A line is masked by replacing each protected span (``【…】``,
``《…》``, ``〔…〕``, ``『…』``, ``「…」``, ``系統：``, a run of symbol glyphs) with a token
``<k0/>`` numbered per line. The engine translates the masked line; ``validate`` checks the
tokens came back intact and ``restore`` puts the canonical English back, asking a
``TermResolver`` (``GlossaryResolver`` for the glossaries).

The English keeps the source brackets (``【Duel】``). A span the resolver does not know keeps
its Japanese; that is not a failure (the translator counts them).
"""

import importlib
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from bs_database.glossary import FamilyEntry, Glossary


class SpanKind(StrEnum):
    """The protected classes of ADR 0012 decision 3."""

    KEYWORD = "keyword"  # 【…】
    GUILLEMET = "guillemet"  # 《…》
    QUALIFIER = "qualifier"  # 〔…〕
    TIMING = "timing"  # 『…』
    NAME = "name"  # 「…」
    FAMILY_LABEL = "family_label"  # 系統：
    SYMBOLS = "symbols"  # a run of two or more symbol glyphs


@dataclass(frozen=True)
class Span:
    """A protected span: ``text`` as written, ``inner`` the text inside its brackets."""

    kind: SpanKind
    text: str
    inner: str


_BRACKETS: dict[str, tuple[SpanKind, str]] = {
    "【": (SpanKind.KEYWORD, "】"),
    "《": (SpanKind.GUILLEMET, "》"),
    "〔": (SpanKind.QUALIFIER, "〕"),
    "『": (SpanKind.TIMING, "』"),
    "「": (SpanKind.NAME, "」"),
}
FAMILY_LABEL = "系統："
MAX_NAME_LENGTH = 20
_HIRAGANA_RE = re.compile(r"[ぁ-ゟ]")

_TOKEN = r"<\s*k\s*(\d+)\s*/\s*>"
_TOKEN_RE = re.compile(_TOKEN)
_RESIDUE_RE = re.compile(r"<\s*/?\s*k|/\s*>")
_QUOTED_RE = re.compile(rf"([\"“「‘])\s*({_TOKEN})\s*([\"”」’])")
_QUOTE_PAIRS = {'"': '"', "“": "”", "「": "」", "‘": "’"}


def token(index: int) -> str:
    """The placeholder for span ``index`` of a line."""
    return f"<k{index}/>"


def span_pattern(glyphs: Iterable[str]) -> re.Pattern[str]:
    """Regex of protected spans; a symbol glyph only counts as part of a run of two or more."""
    parts = [f"{re.escape(o)}[^{re.escape(c)}]*{re.escape(c)}" for o, (_, c) in _BRACKETS.items()]
    parts.append(re.escape(FAMILY_LABEL))
    cls = "".join(re.escape(g) for g in dict.fromkeys(glyphs))
    if cls:
        parts.append(f"[{cls}]{{2,}}")
    return re.compile("|".join(parts))


def _span(text: str) -> Span:
    if text == FAMILY_LABEL:
        return Span(SpanKind.FAMILY_LABEL, text, "")
    bracket = _BRACKETS.get(text[0])
    if bracket is None:
        return Span(SpanKind.SYMBOLS, text, text)
    return Span(bracket[0], text, text[1:-1])


def protect(line: str, pattern: re.Pattern[str]) -> tuple[str, list[Span]]:
    """Replace each protected span of ``line`` by its token; return (masked, spans)."""
    spans: list[Span] = []

    def sub(m: re.Match[str]) -> str:
        spans.append(_span(m.group(0)))
        return token(len(spans) - 1)

    return pattern.sub(sub, line), spans


def _unquote(m: re.Match[str]) -> str:
    return m.group(2) if _QUOTE_PAIRS[m.group(1)] == m.group(4) else m.group(0)


def validate(translated: str, spans: Sequence[Span]) -> str | None:
    """The translated line with canonical tokens, or ``None`` when it is not valid.

    Valid: the multiset of tokens equals the one sent (order is free) and no marker residue
    is left. Quotes the model put around a token are removed, but only symmetric pairs, so a
    real ``'`` stays.
    """
    text = _QUOTED_RE.sub(_unquote, translated)
    found = Counter(int(m.group(1)) for m in _TOKEN_RE.finditer(text))
    if found != Counter(range(len(spans))):
        return None
    if _RESIDUE_RE.search(_TOKEN_RE.sub("", text)):
        return None
    text = _TOKEN_RE.sub(lambda m: token(int(m.group(1))), text).strip()
    return text or None


class TermResolver(Protocol):
    """Gives the canonical English of a protected span."""

    def resolve(self, kind: SpanKind, jp: str) -> str | None:
        """English for ``jp`` (the text inside the brackets; the glyph run for ``SYMBOLS``).

        ``None`` means unknown: the span keeps its Japanese.
        """
        ...


def identity(text: str) -> str:
    """The default romaniser: leaves the Japanese as it is."""
    return text


def kakasi_romaniser() -> Callable[[str], str]:
    """Hepburn romaniser backed by ``pykakasi`` (optional ``mt`` group, imported here).

    Raises ``ImportError`` when ``pykakasi`` is not installed.
    """
    kks = importlib.import_module("pykakasi").kakasi()

    def romanise(jp: str) -> str:
        words = (item["hepburn"] for item in kks.convert(jp))
        return " ".join(w[:1].upper() + w[1:] for w in words if w)

    return romanise


class GlossaryResolver:
    """Resolves spans from the glossaries, the card name map and the timing map.

    Bracketed terms: ``keywords``, ``card_types``, then ``timings``. ``「…」``: a family
    ``en``, then ``card_names``, then ``romanise(jp)`` (counted in ``fallbacks``). A
    name containing ``。``, a space or hiragana, or longer than ``MAX_NAME_LENGTH``, is not a
    name: unknown.
    ``系統：`` is ``Family:``. A glyph run is the symbols' ``en`` joined by spaces, unknown if
    any glyph is not a symbol.
    """

    def __init__(
        self,
        glossary: Glossary,
        *,
        card_names: Mapping[str, str] | None = None,
        timings: Mapping[str, str] | None = None,
        romanise: Callable[[str], str] = identity,
    ) -> None:
        self._glossary = glossary
        self._card_names = card_names or {}
        self._timings = timings or {}
        self._romanise = romanise
        self.fallbacks = 0  # names romanised because no glossary or name map knew them

    def resolve(self, kind: SpanKind, jp: str) -> str | None:
        if kind is SpanKind.FAMILY_LABEL:
            return "Family:"
        if kind is SpanKind.NAME:
            return self._name(jp)
        if kind is SpanKind.SYMBOLS:
            entries = [self._glossary.lookup("symbols", g) for g in jp]
            if any(e is None for e in entries):
                return None
            return " ".join(e.en for e in entries if e is not None)
        for glossary_kind in ("keywords", "card_types"):
            entry = self._glossary.lookup(glossary_kind, jp)
            if entry is not None and entry.en:
                return entry.en
        return self._timings.get(jp)

    def _name(self, jp: str) -> str | None:
        family = self._glossary.lookup("families", jp)
        if isinstance(family, FamilyEntry) and family.en:
            return family.en
        known = self._card_names.get(jp)
        if known:
            return known
        # Not a name: a sentence or a long quotation would be romanised into junk.
        # 20 characters covers the longest real names and families, which are short.
        # Hiragana means rule text (「相手へのデッキ破棄効果」): a real card name with hiragana
        # is in the card name map, so what is left is translated, not romanised.
        if (
            "。" in jp
            or any(c.isspace() for c in jp)
            or len(jp) > MAX_NAME_LENGTH
            or _HIRAGANA_RE.search(jp)
        ):
            return None
        self.fallbacks += 1
        return self._romanise(jp)


def _render(span: Span, resolver: TermResolver) -> str:
    en = resolver.resolve(span.kind, span.inner)
    if en is None:
        return span.text
    if span.kind in (SpanKind.FAMILY_LABEL, SpanKind.SYMBOLS):
        return en
    return f"{span.text[0]}{en}{span.text[-1]}"


@dataclass(frozen=True)
class SpanPlan:
    """A parameter span as a template: literal English parts and slots for nested JP segments.

    ``parts`` holds strings (kept as they are) and ints (an index into ``nested``).
    """

    parts: tuple[str | int, ...]
    nested: tuple[str, ...]

    @property
    def template(self) -> str:
        """The parts joined, a slot written ``{i}``."""
        return "".join(f"{{{p}}}" if isinstance(p, int) else p for p in self.parts)


_OPENERS = {"【": "】", "《": "》", "〔": "〕", "『": "』", "「": "」", "(": ")", "（": "）"}
_CLOSERS = frozenset(_OPENERS.values())
_COST_RE = re.compile(r"コスト(\d+)(?:[(（]([^()（）]*)[)）])?")
_NAME_RE = re.compile(r"「[^「」]*」")
# a name has no bracket, digit or cost word; such a list is rule text for the engine
_NOT_A_NAME_RE = re.compile(r"[【】《》〔〕『』「」()（）\d]|コスト")
_COLON = "："
# Heads whose slash list is names. Measured on the full scrape (23,981 effect texts): of the 14
# heads with a bare slash list only チーム holds names; the others are triggers (バースト),
# colours (装甲 family) or rule text (転召 ``星魂/ボイド``), which go to the engine.
_NAME_LIST_HEADS = frozenset({"チーム"})


def _balanced(text: str) -> bool:
    stack: list[str] = []
    for c in text:
        if c in _OPENERS:
            stack.append(_OPENERS[c])
        elif c in _CLOSERS and (not stack or stack.pop() != c):
            return False
    return not stack


def _split_group(args: str) -> tuple[str, str | None]:
    """Split a trailing ``(…)``/``（…）`` group off ``args``: (rest, group inner)."""
    if not args or args[-1] not in ")）":
        return args, None
    depth = 0
    for i in range(len(args) - 1, -1, -1):
        if args[i] in ")）":
            depth += 1
        elif args[i] in "(（":
            depth -= 1
            if depth == 0:
                return args[:i], args[i + 1 : -1]
    return args, None


class _Plan:
    """Builds the parts of one ``SpanPlan``."""

    def __init__(self, resolver: TermResolver) -> None:
        self.resolver = resolver
        self.head = ""  # the Japanese head of the span being planned
        self.parts: list[str | int] = []
        self.nested: list[str] = []

    def text(self, text: str) -> None:
        self.parts.append(text)

    def slot(self, jp: str) -> None:
        if jp not in self.nested:
            self.nested.append(jp)
        self.parts.append(self.nested.index(jp))

    def plan(self) -> SpanPlan:
        return SpanPlan(tuple(self.parts), tuple(self.nested))

    def number_or_glyphs(self, m: str) -> str | None:
        """``2`` as it is; a run such as ``紫2青1`` as ``Purple 2 Blue 1``."""
        words: list[str] = []
        for run in re.findall(r"\d+|\D+", m):
            en = run if run.isdigit() else self.resolver.resolve(SpanKind.SYMBOLS, run)
            if en is None:
                return None
            words.append(en)
        return " ".join(words) or None

    def cost(self, piece: str, group: str | None) -> bool | None:
        """Render ``コストN(M)``: ``None`` no match, else whether ``group`` was consumed."""
        m = _COST_RE.fullmatch(piece)
        if m is None:
            return None
        n, inner = m.groups()
        if inner is not None:
            glyphs = self.number_or_glyphs(inner)
            if glyphs is None:
                return None
            self.text(f"Cost {n}({glyphs})")
            return False
        glyphs = self.number_or_glyphs(group) if group else None
        if glyphs is not None:
            self.text(f"Cost {n}({glyphs})")
            return True
        self.text(f"Cost {n}")
        return False

    def list_of(self, kind: SpanKind, piece: str, minimum: int) -> str | None:
        """A slash list whose parts all resolve as ``kind``, joined by ``/``."""
        parts = piece.split("/")
        if len(parts) < minimum or not all(parts):
            return None
        if kind is SpanKind.NAME and any(_NOT_A_NAME_RE.search(p) for p in parts):
            return None
        out: list[str] = []
        for p in parts:
            en = self.resolver.resolve(kind, p)
            if en is None:
                return None
            out.append(en)
        return "/".join(out)

    def team_list(self, piece: str) -> str | None:
        """A ``チーム`` slash list (one name or more): each part from the keywords, else a name.

        A team name curated in ``keywords.csv`` wins over the name rules, which romanise.
        """
        parts = piece.split("/")
        if not all(parts) or any(_NOT_A_NAME_RE.search(p) for p in parts):
            return None
        out: list[str] = []
        for p in parts:
            en = self.resolver.resolve(SpanKind.KEYWORD, p) or self.resolver.resolve(
                SpanKind.NAME, p
            )
            if en is None:
                return None
            out.append(en)
        return "/".join(out)

    def piece(self, piece: str) -> None:
        """Render one piece of the arguments; an unbalanced one stays Japanese."""
        if piece.isdigit():
            self.text(piece)
        elif (colours := self.list_of(SpanKind.SYMBOLS, piece, 1)) is not None:
            self.text(colours)
        elif self.head in _NAME_LIST_HEADS and (names := self.team_list(piece)) is not None:
            self.text(names)
        elif _NAME_RE.fullmatch(piece) and (
            en := self.resolver.resolve(SpanKind.NAME, piece[1:-1])
        ):
            self.text(f"「{en}」")
        elif _balanced(piece):
            self.slot(piece)
        else:
            self.text(piece)

    def group(self, group: str) -> None:
        self.text("(")
        if group.isdigit():
            self.text(group)
        elif (en := self.resolver.resolve(SpanKind.SYMBOLS, group)) is not None:
            self.text(en)
        elif _balanced(group):
            self.slot(group)
        else:
            self.text(group)
        self.text(")")

    def args(self, args: str) -> None:
        rest, group = _split_group(args)
        consumed = self.cost(rest, group)
        if consumed is None and rest:
            self.piece(rest)
        if group is not None and not consumed:
            if rest:
                self.text(" ")
            self.group(group)


def _cost_plan(span: Span, resolver: TermResolver) -> SpanPlan | None:
    """``コストN(M)`` without a head as ``Cost N(M)``; ``None`` when it is anything else."""
    plan = _Plan(resolver)
    plan.text(span.text[0])
    rest, group = _split_group(span.inner)
    consumed = plan.cost(rest, group)
    if consumed is None or (group is not None and not consumed):
        return None
    plan.text(span.text[-1])
    return plan.plan()


def plan_span(span: Span, resolver: TermResolver) -> SpanPlan | None:
    """The template of a span the resolver does not know whole, or ``None`` (keeps its JP).

    ``X：args`` with a known head ``X`` becomes ``Head: …``, the arguments rendered by the
    fixed rules (numbers, ``コストN(M)``, colours, names) or as nested JP segments for the
    engine. ``コストN(M)`` alone is ``Cost N(M)``. A ``〔…〕`` with an unknown head is one
    nested segment inside its brackets, and so is a ``「…」`` that is not a name (a sentence).
    See docs/architecture/translation.md.
    """
    kinds = (SpanKind.KEYWORD, SpanKind.GUILLEMET, SpanKind.QUALIFIER, SpanKind.NAME)
    if span.kind not in kinds:
        return None
    inner = span.inner
    plan = _Plan(resolver)
    plan.text(span.text[0])
    if span.kind is SpanKind.NAME:
        # a quote the NAME rule refused (a sentence, spaces, too long): one nested segment
        if not inner.strip() or not _balanced(inner):
            return None
        plan.slot(inner)
        plan.text(span.text[-1])
        return plan.plan()
    head, colon, args = inner.partition(_COLON)
    en_head = resolver.resolve(SpanKind.KEYWORD, head) if colon else None
    if en_head is not None and args:
        plan.head = head
        plan.text(f"{en_head}: ")
        plan.args(args)
    elif not colon and inner.startswith("コスト") and (cost := _cost_plan(span, resolver)):
        return cost
    elif span.kind is SpanKind.QUALIFIER and inner and _balanced(inner):
        plan.slot(inner)
    else:
        return None
    plan.text(span.text[-1])
    return plan.plan()


def render_plan(plan: SpanPlan, translations: Mapping[str, str]) -> str:
    """The plan with each slot filled from ``translations`` (JP text -> English), else its JP."""
    return "".join(
        translations.get(plan.nested[p], plan.nested[p]) if isinstance(p, int) else p
        for p in plan.parts
    )


def restore(
    validated: str,
    spans: Sequence[Span],
    resolver: TermResolver,
    plans: Mapping[int, SpanPlan] | None = None,
    nested: Mapping[str, str] | None = None,
) -> str:
    """Replace each token of a validated line by the rendering of its span.

    ``Family:`` gets a space after it when the next character is not whitespace. A span with
    a plan (by index) is rendered from it, its slots filled from ``nested`` (JP -> English).
    """

    def sub(m: re.Match[str]) -> str:
        index = int(m.group(1))
        span = spans[index]
        if plans is not None and index in plans:
            return render_plan(plans[index], nested or {})
        text = _render(span, resolver)
        nxt = m.string[m.end() : m.end() + 1]
        if span.kind is SpanKind.FAMILY_LABEL and text != span.text and nxt and not nxt.isspace():
            text += " "
        return text

    return _TOKEN_RE.sub(sub, validated)


_SENTENCE_RE = re.compile(r"[^。]*。|[^。]+")


def split_sentences(line: str, pattern: re.Pattern[str]) -> list[str]:
    """Split ``line`` after each ``。`` outside protected spans (kept on its sentence).

    The line is masked first, so a ``。`` inside ``「あ。い」`` is never a boundary. Blank
    pieces are dropped.
    """
    masked, spans = protect(line, pattern)
    pieces = [s for s in _SENTENCE_RE.findall(masked) if s.strip()]
    return [_TOKEN_RE.sub(lambda m: spans[int(m.group(1))].text, s) for s in pieces]
