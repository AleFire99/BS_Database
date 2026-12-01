"""normalize_page and the tree runner (#93)."""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeEngine, ScriptedEngine, TokenEngine
from golden_support import (
    card_fixture_names,
    parse_fixture,
    real_glossary,
    uncurated_glossary,
    write_parsed_fixture,
)

from bs_database.normalize.pipeline import TreeResult, normalize_page, normalize_tree
from bs_database.normalize.protection import build_protection
from bs_database.translate import NullTranslator, ProtectedTranslator, protected
from bs_database.translate.cache import TranslationCache
from bs_database.translate.cached import CachedTranslator
from bs_database.translate.types import Lang, TranslationResult, Translator


def _cache(tmp_path: Path) -> TranslationCache:
    return TranslationCache(tmp_path / "translations.sqlite")


def _hash_tree(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize("name", card_fixture_names())
def test_fixtures_have_no_closed_unmapped_terms(name: str) -> None:
    result = normalize_page(parse_fixture(name), real_glossary())
    assert [t for t in result.unmapped if t.closed] == []


def test_normalize_page_is_deterministic() -> None:
    page = parse_fixture("card_flip.html")
    assert normalize_page(page, real_glossary()) == normalize_page(page, real_glossary())


def test_codes_and_name_fields() -> None:
    result = normalize_page(parse_fixture("card_spirit_bs01.html"), real_glossary())
    first = result.entries[0]
    assert first.name_en == "Goradon"
    assert (first.en_source, first.en_status) == ("batspi", "reviewed")
    assert first.gameplay.card_type_code == "spirit"
    assert [c.code for c in first.gameplay.colors] == ["red"]
    assert [f.code for f in first.gameplay.families] == ["reptile_beast"]
    assert first.gameplay.families[0].en_source == "manual"
    assert {p.rarity_code for p in result.printings} == {"C"}


def test_header_that_fails_keeps_the_timing_english() -> None:
    page = parse_fixture("card_spirit_header_timing.html")
    entry = page.entries[0]
    assert entry.text is not None
    effects = tuple(
        replace(e, header="《転醒：X》" + (e.header or "")) if e.timing else e
        for e in entry.text.effects
    )
    text = replace(entry.text, effects=effects)
    page = replace(page, entries=(replace(entry, text=text), *page.entries[1:]))
    result = normalize_page(page, real_glossary())
    assert result.entries[0].text is not None
    timed = [e for e in result.entries[0].text.effects if e.timing_jp]
    assert timed
    assert all(e.timing_en and e.header_en is None for e in timed)


def test_pending_when_no_batspi_name() -> None:
    result = normalize_page(parse_fixture("card_spirit.html"), real_glossary())
    entry = result.entries[0]
    assert (entry.name_en, entry.en_source, entry.en_status) == (None, None, "pending")
    assert result.printings[0].variant_code == "secret"
    assert result.printings[0].product_name_en is None


def test_uncurated_families_are_listed_apart_and_sorted() -> None:
    result = normalize_page(parse_fixture("card_flip.html"), uncurated_glossary())
    assert result.unmapped == ()
    assert result.uncurated
    assert all(t.kind in ("families", "keywords") for t in result.uncurated)
    assert list(result.uncurated) == sorted(
        set(result.uncurated), key=lambda t: (t.kind, t.jp, t.number)
    )


def test_product_type_marker_and_name_keyword() -> None:
    result = normalize_page(parse_fixture("card_promo.html"), real_glossary())
    by_name = {p.product_name_jp: p.product_type_code for p in result.printings}
    assert by_name["プロモーションカード"] == "promo"
    assert by_name["バトスピショップバトル"] == "promo"  # name keyword, no marker or code


def test_tree_writes_same_stem_and_is_idempotent(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    sources = [write_parsed_fixture(parsed, n) for n in ("card_spirit.html", "card_flip.html")]
    first = normalize_tree(parsed, out, real_glossary(), NullTranslator())
    assert (first.written, first.failed) == (2, ())
    for src in sources:
        target = out / "batspi" / src.name
        document = json.loads(target.read_text(encoding="utf-8"))
        assert document["schema_version"] == "1.4.0"
        assert document["parsed_schema_version"] == "2.1.0"
        assert document["provenance"]["source"] == "batspi"
    snapshot = _hash_tree(out)
    normalize_tree(parsed, out, real_glossary(), NullTranslator())
    assert _hash_tree(out) == snapshot


def test_tree_leaves_parsed_unchanged(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    write_parsed_fixture(parsed, "card_spirit.html")
    before = _hash_tree(parsed)
    normalize_tree(parsed, tmp_path / "normalized", real_glossary(), NullTranslator())
    assert _hash_tree(parsed) == before


def test_closed_unmapped_term_fails_the_page_but_not_the_run(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    good = write_parsed_fixture(parsed, "card_spirit.html")
    bad = write_parsed_fixture(parsed, "card_magic.html")
    document = json.loads(bad.read_text(encoding="utf-8"))
    document["page"]["entries"][0]["gameplay"]["card_type"] = "謎のタイプ"
    bad.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    result = normalize_tree(parsed, out, real_glossary(), NullTranslator())
    assert (result.written, result.failed) == (1, (bad,))
    assert result.closed == 1
    assert (out / "batspi" / good.name).is_file()
    assert not (out / "batspi" / bad.name).exists()


def _break_schema(path: Path) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    document["schema_version"] = "1.0.0"
    path.write_text(json.dumps(document), encoding="utf-8")


def _break_page_schema(path: Path) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    document["page"]["schema_version"] = "1.0.0"
    path.write_text(json.dumps(document), encoding="utf-8")


def _break_json(path: Path) -> None:
    path.write_text("{not json", encoding="utf-8")


def _drop_key(path: Path) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    del document["page"]["entries"]
    path.write_text(json.dumps(document), encoding="utf-8")


def _make_directory(path: Path) -> None:
    path.unlink()
    path.mkdir()


@pytest.mark.parametrize(
    "breaker", [_break_schema, _break_page_schema, _break_json, _drop_key, _make_directory]
)
def test_unreadable_parsed_file_is_counted_failed(
    tmp_path: Path, breaker: Callable[[Path], None]
) -> None:
    parsed = tmp_path / "parsed"
    path = write_parsed_fixture(parsed, "card_spirit.html")
    breaker(path)
    result = normalize_tree(parsed, tmp_path / "normalized", real_glossary(), NullTranslator())
    assert (result.written, result.failed) == (0, (path,))


def test_empty_tree(tmp_path: Path) -> None:
    result = normalize_tree(tmp_path / "none", tmp_path / "out", real_glossary(), NullTranslator())
    assert (result.written, result.failed, result.unmapped) == (0, (), ())


def _written(out: Path) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(out.rglob("*.json"))}


def test_tree_translates_names_families_and_products(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    write_parsed_fixture(parsed, "card_flip.html")
    engine = FakeEngine()
    result = normalize_tree(
        parsed, out, real_glossary(), CachedTranslator(engine, _cache(tmp_path))
    )
    (document,) = (json.loads(t) for t in _written(out).values())
    page = document["page"]
    first = page["entries"][0]
    assert (first["name_en"], first["en_status"]) == (f"<{first['name_jp']}>", "machine")
    assert page["printings"][0]["product_en_source"] == "machine"
    assert len(engine.calls) == 1
    assert engine.calls[0] == result.requests.ordered()
    assert {r.status for r in result.translations.values()} == {"machine"}


def test_failed_page_sends_nothing_to_the_engine(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    bad = write_parsed_fixture(parsed, "card_magic.html")
    document = json.loads(bad.read_text(encoding="utf-8"))
    document["page"]["entries"][0]["gameplay"]["card_type"] = "謎のタイプ"
    bad.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    engine = FakeEngine()
    result = normalize_tree(
        parsed, tmp_path / "out", real_glossary(), CachedTranslator(engine, _cache(tmp_path))
    )
    assert result.failed == (bad,)
    assert engine.calls == []


def test_null_translator_output_has_pending_status_and_no_text(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    write_parsed_fixture(parsed, "card_spirit.html")
    normalize_tree(parsed, out, real_glossary(), NullTranslator())
    (document,) = (json.loads(t) for t in _written(out).values())
    entry = document["page"]["entries"][0]
    assert (entry["name_en"], entry["en_source"], entry["en_status"]) == (None, None, "pending")


def test_max_chars_zero_leaves_texts_pending(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    write_parsed_fixture(parsed, "card_flip.html")
    engine = FakeEngine()
    translator = CachedTranslator(engine, _cache(tmp_path), max_chars=0)
    result = normalize_tree(parsed, out, real_glossary(), translator)
    assert engine.calls == []
    assert {r.status for r in result.translations.values()} == {"pending"}


def test_second_run_makes_no_engine_calls(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    for name in card_fixture_names():
        write_parsed_fixture(parsed, name)
    engine = FakeEngine()
    cache = _cache(tmp_path)
    normalize_tree(parsed, tmp_path / "one", real_glossary(), CachedTranslator(engine, cache))
    assert engine.calls
    engine.calls.clear()
    normalize_tree(parsed, tmp_path / "two", real_glossary(), CachedTranslator(engine, cache))
    assert engine.calls == []
    assert _written(tmp_path / "one") == _written(tmp_path / "two")


def test_second_run_of_the_text_phase_makes_no_engine_calls(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    for name in card_fixture_names():
        write_parsed_fixture(parsed, name)
    glossary = real_glossary()
    engine = TokenEngine()
    cache = _cache(tmp_path)

    def run(out: Path) -> None:
        cached = CachedTranslator(engine, cache)

        def texts(names: Mapping[str, str]) -> Translator:
            return protected(cached, build_protection(glossary, names))

        normalize_tree(parsed, out, glossary, cached, texts)

    run(tmp_path / "one")
    assert engine.calls
    engine.calls.clear()
    run(tmp_path / "two")
    assert engine.calls == []
    assert _written(tmp_path / "one") == _written(tmp_path / "two")


class _RewritingTranslator:
    """Rewrites a parsed file during ``translate`` (between the two passes)."""

    name = "rewriter"

    def __init__(self, action: Callable[[], None]) -> None:
        self.action = action

    def translate(
        self, texts: Sequence[str], *, src: Lang = "jp", tgt: Lang = "en"
    ) -> list[TranslationResult]:
        self.action()
        return [TranslationResult(None, "pending", self.name) for _ in texts]


def test_page_that_gains_a_closed_term_between_passes_is_failed(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    path = write_parsed_fixture(parsed, "card_magic.html")

    def corrupt() -> None:
        document = json.loads(path.read_text(encoding="utf-8"))
        document["page"]["entries"][0]["gameplay"]["card_type"] = "謎のタイプ"
        path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    result = normalize_tree(parsed, out, real_glossary(), _RewritingTranslator(corrupt))
    assert (result.written, result.failed) == (0, (path,))
    assert not (out / "batspi" / path.name).exists()


def test_page_that_becomes_unreadable_between_passes_is_failed(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    path = write_parsed_fixture(parsed, "card_magic.html")

    def break_file() -> None:
        path.write_text("{bad", encoding="utf-8")

    translator = _RewritingTranslator(break_file)
    result = normalize_tree(parsed, tmp_path / "normalized", real_glossary(), translator)
    assert (result.written, result.failed) == (0, (path,))


def test_same_text_as_family_and_name_is_translated_once_for_both(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    path = write_parsed_fixture(parsed, "card_flip.html")
    document = json.loads(path.read_text(encoding="utf-8"))
    entry = document["page"]["entries"][0]
    family = entry["gameplay"]["families"][0]
    entry["name_jp"] = family
    entry["name_en"] = None
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    engine = FakeEngine()
    normalize_tree(parsed, out, uncurated_glossary(), CachedTranslator(engine, _cache(tmp_path)))
    assert engine.calls[0].count(family) == 1
    page = json.loads(next(out.rglob("*.json")).read_text(encoding="utf-8"))["page"]
    first = page["entries"][0]
    assert first["name_en"] == f"<{family}>"
    fams = {f["jp"]: f["en"] for f in first["gameplay"]["families"]}
    assert fams[family] == f"<{family}>"


def test_engine_receives_families_then_names_then_products_sorted(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    for name in card_fixture_names():
        write_parsed_fixture(parsed, name)
    engine = FakeEngine()
    result = normalize_tree(
        parsed, tmp_path / "out", uncurated_glossary(), CachedTranslator(engine, _cache(tmp_path))
    )
    sent = [t for call in engine.calls for t in call]  # chunks of 50, in order
    r = result.requests
    assert r.families and r.names and r.products
    assert sent == [*r.families, *r.names, *r.products]
    for part in (r.families, r.names, r.products):
        assert list(part) == sorted(part)


def test_condition_english_defaults_to_pending() -> None:
    result = normalize_page(parse_fixture("card_spirit.html"), real_glossary())
    texts = [e.text for e in result.entries if e.text is not None]
    assert texts
    for text in texts:
        assert (text.fusion_conditions_en, text.fusion_en_source, text.fusion_en_status) == (
            None,
            None,
            "pending",
        )
        assert (text.summon_condition_en, text.summon_en_source, text.summon_en_status) == (
            None,
            None,
            "pending",
        )


class _Recorder:
    """A translator spy: forwards to ``inner`` and records every call."""

    def __init__(self, inner: CachedTranslator) -> None:
        self.inner = inner
        self.name = inner.name
        self.calls: list[list[str]] = []

    def translate(
        self, texts: Sequence[str], *, src: Lang = "jp", tgt: Lang = "en"
    ) -> list[TranslationResult]:
        self.calls.append(list(texts))
        return self.inner.translate(texts, src=src, tgt=tgt)


def _text_run(
    tmp_path: Path, engine: FakeEngine, *, max_chars: int | None = None
) -> tuple[TreeResult, Path, _Recorder, list[Mapping[str, str]]]:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    for name in ("card_brave.html", "card_flip.html"):
        write_parsed_fixture(parsed, name)
    base = CachedTranslator(engine, _cache(tmp_path), max_chars=max_chars)
    phase1, phase2 = _Recorder(base), _Recorder(base)
    maps: list[Mapping[str, str]] = []

    def make(names: Mapping[str, str]) -> _Recorder:
        maps.append(names)
        return phase2

    result = normalize_tree(parsed, out, uncurated_glossary(), phase1, make)
    return result, out, phase2, maps


def _texts_of(out: Path) -> list[dict[str, Any]]:
    entries = (e for t in _written(out).values() for e in json.loads(t)["page"]["entries"])
    return [e["text"] for e in entries if e["text"] is not None]


def test_texts_are_translated_in_a_second_call_after_the_names(tmp_path: Path) -> None:
    result, out, phase2, maps = _text_run(tmp_path, FakeEngine())
    assert len(phase2.calls) == 1
    assert phase2.calls[0] == result.text_requests.ordered()
    assert len(maps) == 1
    assert {r.status for r in result.text_translations.values()} == {"machine"}
    for text in _texts_of(out):
        for effect in text["effects"]:
            assert (effect["text_en"], effect["en_status"]) == (f"<{effect['text_jp']}>", "machine")
        if text["flavor_jp"]:
            assert text["flavor_en"] == f"<{text['flavor_jp']}>"
            assert (text["en_source"], text["en_status"]) == ("machine", "machine")
        if text["fusion_conditions_jp"]:
            assert text["fusion_conditions_en"] == [f"<{c}>" for c in text["fusion_conditions_jp"]]
            assert (text["fusion_en_source"], text["fusion_en_status"]) == ("machine", "machine")


def test_name_map_has_batspi_and_machine_names_batspi_first(tmp_path: Path) -> None:
    result, _, _, maps = _text_run(tmp_path, FakeEngine())
    (names,) = maps
    batspi = parse_fixture("card_brave.html").entries[0]
    assert batspi.name_en is not None
    assert names[batspi.name_jp] == batspi.name_en
    machine = [n for n in result.requests.names if result.translations[n].status == "machine"]
    assert machine
    assert all(names[n] == f"<{n}>" for n in machine)


def test_failed_texts_have_no_english_and_failed_status(tmp_path: Path) -> None:
    effect = parse_fixture("card_flip.html").entries[0].text
    assert effect is not None
    bad = effect.effects[0].text
    result, out, _, _ = _text_run(tmp_path, FakeEngine(fail=frozenset({bad})))
    assert result.text_translations[bad].status == "failed"
    seen = [e for t in _texts_of(out) for e in t["effects"] if e["text_jp"] == bad]
    assert seen
    assert all(
        (e["text_en"], e["en_source"], e["en_status"]) == (None, None, "failed") for e in seen
    )


def test_budget_zero_leaves_every_text_pending(tmp_path: Path) -> None:
    engine = FakeEngine()
    result, out, _, _ = _text_run(tmp_path, engine, max_chars=0)
    assert engine.calls == []
    assert {r.status for r in result.text_translations.values()} == {"pending"}
    for text in _texts_of(out):
        assert {e["en_status"] for e in text["effects"]} == {"pending"}
        assert text["fusion_en_status"] == "pending"


def test_partial_budget_funds_conditions_before_effects_and_flavors(tmp_path: Path) -> None:
    probe, _, _, _ = _text_run(tmp_path / "probe", FakeEngine())
    phase1 = sum(len(t) for t in probe.requests.ordered())
    conditions = sum(len(t) for t in probe.text_requests.conditions)
    assert conditions
    result, out, _, _ = _text_run(tmp_path / "run", FakeEngine(), max_chars=phase1 + conditions)
    for t in probe.text_requests.conditions:
        assert result.text_translations[t].status == "machine"
    for t in (*probe.text_requests.effects, *probe.text_requests.flavors):
        assert result.text_translations[t].status == "pending"
    fusion = {t["fusion_en_status"] for t in _texts_of(out) if t["fusion_conditions_jp"]}
    assert fusion == {"machine"}


def test_null_translator_output_only_gains_the_defaults(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    for name in ("card_brave.html", "card_ultimate.html"):
        write_parsed_fixture(parsed, name)
    plain = normalize_tree(parsed, tmp_path / "one", real_glossary(), NullTranslator())
    seen: list[Mapping[str, str]] = []

    def make(names: Mapping[str, str]) -> NullTranslator:
        seen.append(names)
        return NullTranslator()

    texted = normalize_tree(parsed, tmp_path / "two", real_glossary(), NullTranslator(), make)
    assert _written(tmp_path / "one") == _written(tmp_path / "two")
    assert plain.text_requests == texted.text_requests
    assert {r.status for r in texted.text_translations.values()} == {"pending"}
    for text in _texts_of(tmp_path / "two"):
        assert (text["fusion_conditions_en"], text["fusion_en_status"]) == (None, "pending")
        assert (text["summon_condition_en"], text["summon_en_status"]) == (None, "pending")


def test_no_text_translator_sends_no_text_requests(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    write_parsed_fixture(parsed, "card_brave.html")
    engine = FakeEngine()
    result = normalize_tree(
        parsed, tmp_path / "out", real_glossary(), CachedTranslator(engine, _cache(tmp_path))
    )
    assert result.text_requests.effects
    assert result.text_translations == {}
    sent = {t for call in engine.calls for t in call}
    assert not sent & set(result.text_requests.ordered())


def test_machine_name_reaches_a_quoted_name_in_effect_text(tmp_path: Path) -> None:
    parsed, out = tmp_path / "parsed", tmp_path / "normalized"
    path = write_parsed_fixture(parsed, "card_flip.html")
    document = json.loads(path.read_text(encoding="utf-8"))
    entry = document["page"]["entries"][0]
    assert entry["name_en"] is None
    entry["text"]["effects"][0]["text"] = f"「{entry['name_jp']}」を破壊する。"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    glossary = real_glossary()
    base = CachedTranslator(FakeEngine(), _cache(tmp_path))
    engine = ScriptedEngine({"<k0/>を破壊する。": "Destroy <k0/>."})

    def protected_texts(names: Mapping[str, str]) -> ProtectedTranslator:
        config = build_protection(glossary, names)
        return ProtectedTranslator(engine, config.resolver, config.glyphs)

    normalize_tree(parsed, out, glossary, base, protected_texts)
    (text,) = (t for t in _texts_of(out) if t["effects"][0]["text_jp"].startswith("「"))
    assert text["effects"][0]["text_en"] == f"Destroy 「<{entry['name_jp']}>」."
