"""Pure translation helpers (#95)."""

from dataclasses import replace

from golden_support import parse_fixture, real_glossary, uncurated_glossary

from bs_database.normalize.pipeline import normalize_page
from bs_database.normalize.records import CardTextRecord, EffectRecord, NormalizedPage
from bs_database.normalize.translation import (
    TextRequests,
    TranslationRequests,
    apply_text_translations,
    apply_translations,
    collect_requests,
    collect_text_requests,
)
from bs_database.translate.types import TranslationResult


def _page(name: str, *, uncurated: bool = False) -> NormalizedPage:
    glossary = uncurated_glossary() if uncurated else real_glossary()
    return normalize_page(parse_fixture(name), glossary)


def _machine(text: str) -> TranslationResult:
    return TranslationResult(text, "machine", "fake")


def test_requests_skip_glossary_and_batspi_names() -> None:
    page = _page("card_spirit_bs01.html")
    requests = collect_requests(page)
    assert page.entries[0].name_en == "Goradon"
    assert page.entries[0].name_jp not in requests.names
    assert all(f.en is not None for e in page.entries for f in e.gameplay.families)
    assert requests.families == ()
    assert requests.products == tuple(sorted({p.product_name_jp for p in page.printings}))


def test_requests_are_sorted_unique_and_ordered() -> None:
    page = _page("card_flip.html", uncurated=True)
    requests = collect_requests(page)
    for part in (requests.families, requests.names, requests.products):
        assert list(part) == sorted(set(part))
    assert requests.ordered() == [*requests.families, *requests.names, *requests.products]
    assert requests.families


def test_blank_texts_are_not_requested() -> None:
    page = _page("card_spirit.html")
    entry = replace(page.entries[0], name_jp="  ")
    assert collect_requests(replace(page, entries=(entry,), printings=())).names == ()


def test_machine_result_fills_names_families_and_products() -> None:
    page = _page("card_flip.html", uncurated=True)
    requests = collect_requests(page)
    results = {t: _machine(f"<{t}>") for t in requests.ordered()}
    out = apply_translations(page, results)
    first = out.entries[0]
    assert (first.name_en, first.en_source, first.en_status) == (
        f"<{first.name_jp}>",
        "machine",
        "machine",
    )
    translated = [f for e in out.entries for f in e.gameplay.families if f.en_source == "machine"]
    assert translated
    assert all(f.en == f"<{f.jp}>" and f.en_status == "machine" for f in translated)
    printing = out.printings[0]
    assert printing.product_name_en == f"<{printing.product_name_jp}>"
    assert (printing.product_en_source, printing.product_en_status) == ("machine", "machine")
    assert out.unmapped == page.unmapped
    assert out.uncurated == page.uncurated


def test_failed_and_pending_results_keep_no_text() -> None:
    page = _page("card_spirit.html")
    name = page.entries[0].name_jp
    product = page.printings[0].product_name_jp
    results = {
        name: TranslationResult(None, "failed", "fake"),
        product: TranslationResult(None, "pending", "fake"),
    }
    out = apply_translations(page, results)
    first = out.entries[0]
    assert (first.name_en, first.en_source, first.en_status) == (None, None, "failed")
    printing = out.printings[0]
    assert (printing.product_name_en, printing.product_en_source) == (None, None)
    assert printing.product_en_status == "pending"


def test_curated_names_are_kept_even_if_results_exist() -> None:
    page = _page("card_spirit_bs01.html")
    results = {e.name_jp: _machine("WRONG") for e in page.entries} | {
        f.jp: _machine("WRONG") for e in page.entries for f in e.gameplay.families
    }
    out = apply_translations(page, results)
    assert out.entries[0].name_en == "Goradon"
    assert (out.entries[0].en_source, out.entries[0].en_status) == ("batspi", "reviewed")
    assert out.entries[0].gameplay.families == page.entries[0].gameplay.families


def test_missing_results_leave_the_page_unchanged() -> None:
    page = _page("card_flip.html")
    assert apply_translations(page, {}) == page


def test_requests_default_is_empty() -> None:
    assert TranslationRequests().ordered() == []


def _with_text(
    effects: tuple[str, ...],
    *,
    flavor: str | None = None,
    fusion: tuple[str, ...] = (),
    summon: str | None = None,
) -> NormalizedPage:
    page = _page("card_spirit_bs01.html")
    entry = page.entries[0]
    assert entry.text is not None
    base = EffectRecord(
        position=1,
        form="plain",
        levels=(),
        label=None,
        keywords=(),
        timing_jp=None,
        header_jp=None,
        text_jp="",
        text_en=None,
        en_source=None,
        en_status="pending",
    )
    text = replace(
        entry.text,
        effects=tuple(replace(base, text_jp=t) for t in effects),
        flavor_jp=flavor,
        fusion_conditions_jp=fusion,
        summon_condition_jp=summon,
    )
    return replace(
        page,
        entries=(replace(entry, text=text), *(replace(e, text=None) for e in page.entries[1:])),
    )


def _only_text(page: NormalizedPage) -> CardTextRecord:
    text = page.entries[0].text
    assert text is not None
    return text


def test_text_requests_are_sorted_deduplicated_and_skip_blanks() -> None:
    page = _with_text(("b", "a", "b", " "), flavor="f", fusion=("y", "x", ""), summon="s")
    requests = collect_text_requests(page)
    assert requests == TextRequests(("s", "x", "y"), ("a", "b"), ("f",))
    assert requests.ordered() == ["s", "x", "y", "a", "b", "f"]


def test_text_requests_ordered_drops_repeats_across_categories() -> None:
    assert TextRequests(("a",), ("a", "b"), ("b",)).ordered() == ["a", "b"]


def test_text_requests_of_a_page_without_text_are_empty() -> None:
    page = _page("card_spirit_bs01.html")
    page = replace(page, entries=tuple(replace(e, text=None) for e in page.entries))
    assert collect_text_requests(page) == TextRequests()


def test_apply_text_machine_fills_effects_flavor_and_conditions() -> None:
    page = _with_text(("e1", "e2"), flavor="f", fusion=("x", "y"), summon="s")
    results = {t: _machine(t.upper()) for t in ("e1", "e2", "f", "x", "y", "s")}
    text = _only_text(apply_text_translations(page, results))
    assert [(e.text_en, e.en_source, e.en_status) for e in text.effects] == [
        ("E1", "machine", "machine"),
        ("E2", "machine", "machine"),
    ]
    assert (text.flavor_en, text.en_source, text.en_status) == ("F", "machine", "machine")
    assert (text.fusion_conditions_en, text.fusion_en_source, text.fusion_en_status) == (
        ("X", "Y"),
        "machine",
        "machine",
    )
    assert (text.summon_condition_en, text.summon_en_source, text.summon_en_status) == (
        "S",
        "machine",
        "machine",
    )


def test_apply_text_failed_and_pending_give_no_english() -> None:
    page = _with_text(("e1", "e2"), flavor="f")
    results = {
        "e1": TranslationResult(None, "failed", "fake"),
        "e2": TranslationResult(None, "pending", "fake"),
        "f": TranslationResult(None, "failed", "fake"),
    }
    text = _only_text(apply_text_translations(page, results))
    assert [(e.text_en, e.en_source, e.en_status) for e in text.effects] == [
        (None, None, "failed"),
        (None, None, "pending"),
    ]
    assert (text.flavor_en, text.en_source, text.en_status) == (None, None, "failed")


def test_condition_row_status_rules() -> None:
    failed = TranslationResult(None, "failed", "fake")
    pending = TranslationResult(None, "pending", "fake")
    cases = {
        "all machine": ({"x": _machine("X"), "y": _machine("Y")}, ("X", "Y"), "machine"),
        "one failed": ({"x": _machine("X"), "y": failed}, None, "failed"),
        "one pending": ({"x": _machine("X"), "y": pending}, None, "pending"),
        "failed beats pending": ({"x": pending, "y": failed}, None, "failed"),
    }
    for label, (results, en, status) in cases.items():
        text = _only_text(apply_text_translations(_with_text((), fusion=("x", "y")), results))
        assert text.fusion_conditions_en == en, label
        assert text.fusion_en_status == status, label
        assert text.fusion_en_source == (None if en is None else "machine"), label


def test_absent_results_and_absent_texts_keep_the_defaults() -> None:
    page = _with_text(("e1",), flavor=None, fusion=(), summon=None)
    text = _only_text(apply_text_translations(page, {}))
    assert text.effects[0].en_status == "pending"
    assert (text.flavor_en, text.en_status) == (None, "pending")
    assert (text.fusion_conditions_en, text.fusion_en_status) == (None, "pending")
    assert (text.summon_condition_en, text.summon_en_status) == (None, "pending")
