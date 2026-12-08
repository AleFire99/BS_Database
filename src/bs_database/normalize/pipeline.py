"""``normalize_page`` and the parsed-to-normalized tree runner (#93, ADR 0008).

``normalize_page`` is pure: no I/O and no settings. ``normalize_tree`` reads
``<parsed_dir>/<source>/<sha>.json`` and writes ``<normalized_dir>/<source>/<sha>.json``
with the same stem, atomically and byte-identically across runs. ``parsed_dir`` is never
written.

``normalize_tree`` streams the tree twice so it never holds every page in memory: pass 1
normalizes each page and keeps only the texts to translate; one batched ``translate`` call
follows; pass 2 normalizes again, applies the results and writes.

The batch has two phases (#159, ADR 0012). Phase 1 translates families, card names and
product names with ``translator``, unprotected (ADR 0008). The ``「…」`` card name map is then
built from the batspi names and the machine names of phase 1. Phase 2 translates effect,
flavor and condition texts with the translator that ``text_translator`` builds from that map
(one deduplicated call; normally the same cached engine behind term protection).
"""

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from bs_database.glossary import Glossary
from bs_database.ingest.atomic import atomic_write
from bs_database.ingest.parsed_store import read_card_page
from bs_database.normalize import regulation, rules
from bs_database.normalize.protection import card_name_map
from bs_database.normalize.records import (
    NORMALIZED_SCHEMA_VERSION,
    SOURCE_BATSPI,
    STATUS_PENDING,
    STATUS_REVIEWED,
    CardTextRecord,
    EffectRecord,
    EntryRecord,
    GameplayRecord,
    NormalizedPage,
    PrintingRecord,
    ReductionRecord,
    UnmappedCollector,
    UnmappedTerm,
)
from bs_database.normalize.translation import (
    TextRequests,
    TranslationRequests,
    apply_text_translations,
    apply_translations,
    collect_requests,
    collect_text_requests,
    collect_texts,
)
from bs_database.parsers.card_models import (
    CardEntry,
    CardPage,
    CardText,
    Effect,
    Gameplay,
    Printing,
)
from bs_database.translate.types import TranslationResult, Translator

log = logging.getLogger(__name__)


def _gameplay(g: Gameplay, number: str, glossary: Glossary, u: UnmappedCollector) -> GameplayRecord:
    return GameplayRecord(
        card_type_jp=g.card_type,
        card_type_code=rules.closed_code(glossary, "card_types", g.card_type, number, u),
        deck_limit=g.deck_limit,
        cost=g.cost,
        reduction=ReductionRecord(
            g.reduction.plain, rules.map_symbols(glossary, g.reduction.parts, number, u)
        ),
        colors=rules.map_colors(glossary, g.colors, number, u),
        symbols=rules.map_symbols(glossary, g.symbols, number, u),
        families=rules.map_families(glossary, g.families, number, u),
        levels=g.levels,
        fusion_bp_bonus=g.fusion_bp_bonus,
        overclock=g.overclock,
        card_class_jp=g.card_class,
        type_mark_jp=g.type_mark,
        card_class_en=rules.closed_en(glossary, "card_classes", g.card_class, number, u),
    )


def _effect(e: Effect, number: str, glossary: Glossary, u: UnmappedCollector) -> EffectRecord:
    return EffectRecord(
        position=e.position,
        form=e.form,
        levels=e.levels,
        label=e.label,
        keywords=rules.map_keywords(glossary, e.keywords, number, u),
        timing_jp=e.timing,
        timing_en=rules.closed_en(glossary, "timings", e.timing, number, u),
        header_jp=e.header,
        header_en=rules.compose_header(glossary, e.header),
        text_jp=e.text,
        text_en=None,
        en_source=None,
        en_status=STATUS_PENDING,
    )


def _text(t: CardText, number: str, glossary: Glossary, u: UnmappedCollector) -> CardTextRecord:
    return CardTextRecord(
        effects=tuple(_effect(e, number, glossary, u) for e in t.effects),
        fusion_conditions_jp=t.fusion_conditions,
        summon_condition_jp=t.summon_condition,
        overclock_condition_jp=t.overclock_condition,
        illustrators=t.illustrators,
        concepts=t.concepts,
        flavor_jp=t.flavor,
        flavor_note_jp=t.flavor_note,
        flavor_en=None,
        en_source=None,
        en_status=STATUS_PENDING,
        other_credits=t.other_credits,
    )


def _entry(e: CardEntry, glossary: Glossary, u: UnmappedCollector) -> EntryRecord:
    has_name = e.name_en is not None
    return EntryRecord(
        number=e.number,
        name_jp=e.name_jp,
        name_en=e.name_en,
        en_source=SOURCE_BATSPI if has_name else None,
        en_status=STATUS_REVIEWED if has_name else STATUS_PENDING,
        gameplay=_gameplay(e.gameplay, e.number, glossary, u),
        text=None if e.text is None else _text(e.text, e.number, glossary, u),
        banned=regulation.is_banned(e.gameplay.type_mark),
        text_deck_limit=(
            None
            if e.text is None
            else regulation.parse_text_deck_limit(f.text for f in e.text.effects)
        ),
    )


def _printing(p: Printing, glossary: Glossary, u: UnmappedCollector) -> PrintingRecord:
    variant_jp, variant = rules.variant_code(glossary, p.note_jp)
    return PrintingRecord(
        number=p.number,
        product_name_jp=p.product_name_jp,
        product_name_en=None,
        product_en_source=None,
        product_en_status=STATUS_PENDING,
        product_href=p.product_href,
        product_code=p.product_code,
        product_type_code=rules.product_type_code(glossary, p.product_name_jp, p.product_code),
        rarity_jp=p.rarity,
        rarity_code=rules.rarity_code(glossary, p.rarity, p.number, u),
        variant_jp=variant_jp,
        variant_code=variant,
        detail_jp=p.detail_jp,
        note_jp=p.note_jp,
        block_icon=p.block_icon,
        release_date=p.release_date,
        section=p.section,
    )


def normalize_page(page: CardPage, glossary: Glossary) -> NormalizedPage:
    """Map every Japanese glyph of ``page`` to a code. Pure and deterministic."""
    u = UnmappedCollector()
    entries = tuple(_entry(e, glossary, u) for e in page.entries)
    printings = tuple(_printing(p, glossary, u) for p in page.printings)
    return NormalizedPage(
        url=page.url,
        title_jp=page.title_jp,
        entries=entries,
        differences=page.differences,
        printings=printings,
        images=page.images,
        unmapped=u.terms(),
        uncurated=u.uncurated_terms(),
    )


@dataclass(frozen=True, slots=True)
class TreeResult:
    """Outcome of one :func:`normalize_tree` run.

    ``requests`` are the names, products and families sent for translation and ``translations``
    their results; ``texts`` are all distinct ones of the written pages. ``text_requests`` and
    ``text_translations`` are the same for effect, flavor and condition texts (phase 2).
    ``unmapped_pages`` and ``uncurated_pages`` map ``(kind, jp)`` to the URLs of the pages
    where it was seen.
    Terms, ``requests`` and ``texts`` describe the parsed tree as pass 1 read it; ``written``
    and ``failed`` are final, so a page that changed or broke between the passes is failed.
    ``headers_composed`` counts the effects of the written pages whose header got an English
    text, ``header_residues`` maps why the others did not to an effect count (#157).
    """

    written: int
    failed: tuple[Path, ...]
    unmapped: tuple[UnmappedTerm, ...]
    uncurated: tuple[UnmappedTerm, ...] = ()
    requests: TranslationRequests = field(default_factory=TranslationRequests)
    translations: Mapping[str, TranslationResult] = field(default_factory=dict)
    texts: TranslationRequests = field(default_factory=TranslationRequests)
    unmapped_pages: Mapping[tuple[str, str], frozenset[str]] = field(default_factory=dict)
    uncurated_pages: Mapping[tuple[str, str], frozenset[str]] = field(default_factory=dict)
    headers_composed: int = 0
    header_residues: Mapping[str, int] = field(default_factory=dict)
    text_requests: TextRequests = field(default_factory=TextRequests)
    text_translations: Mapping[str, TranslationResult] = field(default_factory=dict)

    @property
    def closed(self) -> int:
        """Number of closed unmapped terms (errors)."""
        return sum(1 for t in self.unmapped if t.closed)


def _count_headers(page: NormalizedPage, glossary: Glossary, residues: dict[str, int]) -> int:
    """Count the composed headers of ``page`` and tally why the others did not compose."""
    composed = 0
    for entry in page.entries:
        for effect in () if entry.text is None else entry.text.effects:
            if not effect.header_jp:
                continue
            if effect.header_en is not None:
                composed += 1
                continue
            why = rules.header_residue(glossary, effect.header_jp) or "(empty)"
            residues[why] = residues.get(why, 0) + 1
    return composed


def _load(
    path: Path, glossary: Glossary
) -> tuple[CardPage, dict[str, object], NormalizedPage] | None:
    """Read and normalize one parsed file; ``None`` (logged) when it cannot be read."""
    try:
        page, provenance = read_card_page(path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.error("cannot read %s: %s", path, exc)
        return None
    return page, provenance, normalize_page(page, glossary)


def _write(
    normalized_dir: Path,
    path: Path,
    page: CardPage,
    provenance: dict[str, object],
    result: NormalizedPage,
) -> None:
    document = {
        "schema_version": NORMALIZED_SCHEMA_VERSION,
        "parsed_schema_version": page.schema_version,
        "url": page.url,
        "provenance": provenance,
        "page": asdict(result),
    }
    target = normalized_dir / path.parent.name / path.name
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    atomic_write(target, text.encode("utf-8"))


def normalize_tree(
    parsed_dir: Path,
    normalized_dir: Path,
    glossary: Glossary,
    translator: Translator,
    text_translator: Callable[[Mapping[str, str]], Translator] | None = None,
) -> TreeResult:
    """Normalize every ``<parsed_dir>/<source>/*.json`` into ``normalized_dir``.

    Card names, product names and families without an English name are translated with
    ``translator`` in one batched call (pass a ``NullTranslator`` to stay offline). A page
    with a closed unmapped term, or a parsed file that cannot be read, is not written, is
    counted as failed and sends nothing to the translator; the run continues. Normalized
    files whose parsed source was deleted are not pruned.

    Effect, flavor and condition texts are translated in a second call, after the names, with
    ``text_translator(card_names)``, given the ``name_jp -> name_en`` map of batspi names and
    machine names. ``None`` leaves these texts ``pending`` (nothing is sent).
    """
    failed: list[Path] = []
    unmapped: list[UnmappedTerm] = []
    uncurated: list[UnmappedTerm] = []
    families: set[str] = set()
    names: set[str] = set()
    products: set[str] = set()
    all_families: set[str] = set()
    all_names: set[str] = set()
    all_products: set[str] = set()
    conditions: set[str] = set()
    effects: set[str] = set()
    flavors: set[str] = set()
    batspi_names: dict[str, str] = {}
    unmapped_pages: dict[tuple[str, str], set[str]] = {}
    uncurated_pages: dict[tuple[str, str], set[str]] = {}
    good: list[Path] = []
    composed = 0
    residues: dict[str, int] = {}
    for path in sorted(parsed_dir.glob("*/*.json")):
        loaded = _load(path, glossary)
        if loaded is None:
            failed.append(path)
            continue
        result = loaded[2]
        unmapped.extend(result.unmapped)
        uncurated.extend(result.uncurated)
        for t in result.unmapped:
            unmapped_pages.setdefault((t.kind, t.jp), set()).add(result.url)
        for t in result.uncurated:
            uncurated_pages.setdefault((t.kind, t.jp), set()).add(result.url)
        if any(t.closed for t in result.unmapped):
            log.error("%s: closed unmapped terms, page not written", path)
            failed.append(path)
            continue
        composed += _count_headers(result, glossary, residues)
        present = collect_texts(result)
        all_families.update(present.families)
        all_names.update(present.names)
        all_products.update(present.products)
        batspi_names.update({e.name_jp: e.name_en for e in result.entries if e.name_en})
        found = collect_text_requests(result)
        conditions.update(found.conditions)
        effects.update(found.effects)
        flavors.update(found.flavors)
        wanted = collect_requests(result)
        families.update(wanted.families)
        names.update(wanted.names)
        products.update(wanted.products)
        good.append(path)
    requests = TranslationRequests(
        tuple(sorted(families)), tuple(sorted(names)), tuple(sorted(products))
    )
    to_send = requests.ordered()
    results = dict(zip(to_send, translator.translate(to_send), strict=True)) if to_send else {}
    text_requests = TextRequests(
        tuple(sorted(conditions)), tuple(sorted(effects)), tuple(sorted(flavors))
    )
    text_results: dict[str, TranslationResult] = {}
    if text_translator is not None and text_requests.ordered():
        name_map = card_name_map(batspi_names, results)
        ordered = text_requests.ordered()
        text_results = dict(zip(ordered, text_translator(name_map).translate(ordered), strict=True))
    written = 0
    for path in good:
        loaded = _load(path, glossary)
        if loaded is None:
            failed.append(path)
            continue
        page, provenance, result = loaded
        if any(t.closed for t in result.unmapped):
            log.error("%s: closed unmapped terms after translation, page not written", path)
            failed.append(path)
            continue
        translated = apply_text_translations(apply_translations(result, results), text_results)
        _write(normalized_dir, path, page, provenance, translated)
        written += 1
    return TreeResult(
        written,
        tuple(failed),
        tuple(unmapped),
        tuple(uncurated),
        requests,
        results,
        TranslationRequests(
            tuple(sorted(all_families)), tuple(sorted(all_names)), tuple(sorted(all_products))
        ),
        {k: frozenset(v) for k, v in unmapped_pages.items()},
        {k: frozenset(v) for k, v in uncurated_pages.items()},
        composed,
        residues,
        text_requests,
        text_results,
    )
