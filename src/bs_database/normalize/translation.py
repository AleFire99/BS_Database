"""Pure helpers that connect normalized pages to a translator (#95, ADR 0008).

No I/O: :func:`collect_requests` lists what needs machine translation and
:func:`apply_translations` returns a new page with the results filled in.

Lookup order: a family English name from the glossary (``manual/reviewed``) and a card name
printed by batspi (``batspi/reviewed``) are kept; every other card name, product name and
family goes to the translator. Effect, flavor and condition texts are translated in a second,
protected phase (#159, ADR 0012): :func:`collect_text_requests` and
:func:`apply_text_translations` are its pure halves.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from bs_database.normalize.records import (
    STATUS_PENDING,
    CardTextRecord,
    EffectRecord,
    EntryRecord,
    FamilyRecord,
    NormalizedPage,
    PrintingRecord,
)
from bs_database.translate.types import TranslationResult


@dataclass(frozen=True, slots=True)
class TranslationRequests:
    """Japanese texts to translate, per category, each sorted and without duplicates."""

    families: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    products: tuple[str, ...] = ()

    def ordered(self) -> list[str]:
        """Families, then names, then products, so short family names fit any budget first."""
        return [*self.families, *self.names, *self.products]


def _needed(texts: list[str]) -> tuple[str, ...]:
    return tuple(sorted({t for t in texts if t.strip()}))


def collect_requests(page: NormalizedPage) -> TranslationRequests:
    """The texts of ``page`` that have no English name yet."""
    families = [f.jp for e in page.entries for f in e.gameplay.families if f.en is None]
    names = [e.name_jp for e in page.entries if e.name_en is None]
    products = [p.product_name_jp for p in page.printings if p.product_name_en is None]
    return TranslationRequests(_needed(families), _needed(names), _needed(products))


def collect_texts(page: NormalizedPage) -> TranslationRequests:
    """Every family, card name and product name of ``page``, with or without English."""
    families = [f.jp for e in page.entries for f in e.gameplay.families]
    names = [e.name_jp for e in page.entries]
    products = [p.product_name_jp for p in page.printings]
    return TranslationRequests(_needed(families), _needed(names), _needed(products))


def _fields(result: TranslationResult) -> tuple[str | None, str | None, str]:
    """``(en, en_source, en_status)`` for a result."""
    if result.status == "machine" and result.text is not None:
        return result.text, "machine", "machine"
    return None, None, result.status


def _family(f: FamilyRecord, results: Mapping[str, TranslationResult]) -> FamilyRecord:
    result = results.get(f.jp)
    if f.en is not None or result is None:
        return f
    en, source, status = _fields(result)
    return replace(f, en=en, en_source=source, en_status=status)


def _entry(e: EntryRecord, results: Mapping[str, TranslationResult]) -> EntryRecord:
    families = tuple(_family(f, results) for f in e.gameplay.families)
    gameplay = replace(e.gameplay, families=families)
    result = results.get(e.name_jp)
    if e.name_en is not None or result is None:
        return replace(e, gameplay=gameplay)
    en, source, status = _fields(result)
    return replace(e, gameplay=gameplay, name_en=en, en_source=source, en_status=status)


def _printing(p: PrintingRecord, results: Mapping[str, TranslationResult]) -> PrintingRecord:
    result = results.get(p.product_name_jp)
    if p.product_name_en is not None or result is None:
        return p
    en, source, status = _fields(result)
    return replace(p, product_name_en=en, product_en_source=source, product_en_status=status)


def apply_translations(
    page: NormalizedPage, results: Mapping[str, TranslationResult]
) -> NormalizedPage:
    """A new page with ``results`` (keyed by Japanese text) applied.

    ``machine`` gives ``en=text`` with source and status ``machine``; ``failed`` and
    ``pending`` give ``en=None``, no source and that status. Fields that already have an
    English name, and texts absent from ``results``, are left as they are.
    """
    return replace(
        page,
        entries=tuple(_entry(e, results) for e in page.entries),
        printings=tuple(_printing(p, results) for p in page.printings),
    )


@dataclass(frozen=True, slots=True)
class TextRequests:
    """Effect, flavor and condition texts to translate, each sorted and without duplicates."""

    conditions: tuple[str, ...] = ()
    effects: tuple[str, ...] = ()
    flavors: tuple[str, ...] = ()

    def ordered(self) -> list[str]:
        """Conditions, then effects, then flavors (short, high-value texts first), no repeats."""
        return list(dict.fromkeys([*self.conditions, *self.effects, *self.flavors]))


def _texts(page: NormalizedPage) -> list[CardTextRecord]:
    return [e.text for e in page.entries if e.text is not None]


def collect_text_requests(page: NormalizedPage) -> TextRequests:
    """Every effect text, flavor text and fusion or summon condition of ``page``."""
    conditions: list[str] = []
    effects: list[str] = []
    flavors: list[str] = []
    for text in _texts(page):
        conditions.extend(text.fusion_conditions_jp)
        if text.summon_condition_jp is not None:
            conditions.append(text.summon_condition_jp)
        effects.extend(e.text_jp for e in text.effects)
        if text.flavor_jp is not None:
            flavors.append(text.flavor_jp)
    return TextRequests(_needed(conditions), _needed(effects), _needed(flavors))


def _effect_text(e: EffectRecord, results: Mapping[str, TranslationResult]) -> EffectRecord:
    result = results.get(e.text_jp)
    if result is None:
        return e
    en, source, status = _fields(result)
    return replace(e, text_en=en, en_source=source, en_status=status)


def _group(
    texts: tuple[str, ...], results: Mapping[str, TranslationResult]
) -> tuple[tuple[str, ...] | None, str | None, str] | None:
    """English items, source and status of a list of texts; ``None`` when none was requested.

    The group is ``machine`` only if every item is; any ``failed`` makes it ``failed``, else
    any ``pending`` makes it ``pending``, and then there is no English at all.
    """
    wanted = [t for t in texts if t.strip()]
    if not wanted or any(t not in results for t in wanted):
        return None
    statuses = [results[t].status for t in wanted]
    if all(
        s == "machine" and results[t].text is not None
        for s, t in zip(statuses, wanted, strict=True)
    ):
        return (
            tuple("" if not t.strip() else str(results[t].text) for t in texts),
            "machine",
            "machine",
        )
    if "failed" in statuses:
        return None, None, "failed"
    return None, None, STATUS_PENDING


def _card_text(t: CardTextRecord, results: Mapping[str, TranslationResult]) -> CardTextRecord:
    changes: dict[str, object] = {"effects": tuple(_effect_text(e, results) for e in t.effects)}
    if t.flavor_jp is not None and (result := results.get(t.flavor_jp)) is not None:
        en, source, status = _fields(result)
        changes.update(flavor_en=en, en_source=source, en_status=status)
    if (fusion := _group(t.fusion_conditions_jp, results)) is not None:
        items, source, status = fusion
        changes.update(fusion_conditions_en=items, fusion_en_source=source, fusion_en_status=status)
    if t.summon_condition_jp is not None:
        summon = _group((t.summon_condition_jp,), results)
        if summon is not None:
            items, source, status = summon
            changes.update(
                summon_condition_en=None if items is None else items[0],
                summon_en_source=source,
                summon_en_status=status,
            )
    return replace(t, **changes)  # type: ignore[arg-type]


def apply_text_translations(
    page: NormalizedPage, results: Mapping[str, TranslationResult]
) -> NormalizedPage:
    """A new page with the effect, flavor and condition ``results`` (keyed by Japanese) applied.

    ``machine`` gives the English with source and status ``machine``; ``failed`` and
    ``pending`` give ``None``, no source and that status. A condition row (the fusion list, the
    summon condition) is ``machine`` only if all its items are. Texts absent from ``results``
    keep their ``None``/``None``/``pending`` default.
    """
    return replace(
        page,
        entries=tuple(
            e if e.text is None else replace(e, text=_card_text(e.text, results))
            for e in page.entries
        ),
    )
