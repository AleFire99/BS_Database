"""The normalize report: content, determinism and renderers (#95)."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fakes import FakeEngine
from golden_support import (
    card_fixture_names,
    parse_fixture,
    real_glossary,
    uncurated_glossary,
    write_parsed_fixture,
)

from bs_database.normalize.pipeline import TreeResult, normalize_tree
from bs_database.normalize.protection import build_protection
from bs_database.normalize.report import (
    REPORT_JSON,
    REPORT_MD,
    build_report,
    render_json,
    render_markdown,
    text_coverage,
    text_failures,
    write_report,
)
from bs_database.normalize.translation import TextRequests
from bs_database.translate import NullTranslator, TranslationResult, Translator, protected
from bs_database.translate.cache import TranslationCache
from bs_database.translate.cached import CachedTranslator


def _fixture_run(
    tmp_path: Path, *, engine: FakeEngine | None = None, uncurated: bool = False
) -> tuple[TreeResult, dict[str, Any]]:
    parsed = tmp_path / "parsed"
    for name in card_fixture_names():
        write_parsed_fixture(parsed, name)
    translator = (
        CachedTranslator(engine, TranslationCache(tmp_path / "t.sqlite"))
        if engine is not None
        else NullTranslator()
    )
    glossary = uncurated_glossary() if uncurated else real_glossary()

    def text_translator(card_names: Mapping[str, str]) -> Translator:
        return protected(translator, build_protection(glossary, card_names))

    result = normalize_tree(parsed, tmp_path / "normalized", glossary, translator, text_translator)
    return result, build_report(result, translator.name, parsed)


def _fixture_families() -> set[str]:
    """Every family printed on a card fixture: all of them are uncurated in ``uncurated=True``."""
    return {
        family
        for name in card_fixture_names()
        for entry in parse_fixture(name).entries
        for family in entry.gameplay.families
    }


def test_fixture_report_has_uncurated_families_and_nothing_unmapped(tmp_path: Path) -> None:
    result, report = _fixture_run(tmp_path, uncurated=True)
    assert report["engine"] == "null"
    assert report["pages"] == {"written": result.written, "failed": []}
    assert report["unmapped"] == {"closed": [], "warnings": []}
    uncurated = report["uncurated"]
    assert len(uncurated) == len(_fixture_families())
    assert {t["kind"] for t in uncurated} == {"families"}
    assert uncurated == sorted(uncurated, key=lambda t: (t["kind"], t["jp"]))
    for term in uncurated:
        assert term["pages"] >= 1
        assert term["samples"] == sorted(term["samples"])
        assert len(term["samples"]) <= 5


def _categories(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [v for k, v in report["translation"].items() if k != "texts"]


def test_translation_counts_with_null_and_fake_engine(tmp_path: Path) -> None:
    _, offline = _fixture_run(tmp_path / "a")
    for c in _categories(offline):
        assert c["machine"] == 0
        assert c["failed"] == 0
        assert c["pending"] == c["distinct"] - c["from_glossary_or_batspi"]
    _, online = _fixture_run(tmp_path / "b", engine=FakeEngine())
    assert online["engine"] == "fake"
    for c in _categories(online):
        assert c["pending"] == 0
        # the fake engine does not keep protected tokens, so some texts fail validation
        assert c["machine"] + c["failed"] == c["distinct"] - c["from_glossary_or_batspi"]
    assert online["translation"]["names"]["machine"] > 0


def test_chars_to_translate_counts_requested_texts(tmp_path: Path) -> None:
    result, report = _fixture_run(tmp_path)
    for category in ("families", "names", "products"):
        requested = getattr(result.requests, category)
        assert report["translation"][category]["chars_to_translate"] == sum(
            len(t) for t in requested
        )
    assert report["translation"]["names"]["chars_to_translate"] > 0
    assert "| To translate (chars) |" in render_markdown(report)


def test_unmapped_and_failed_pages_are_reported(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    bad = write_parsed_fixture(parsed, "card_magic.html")
    document = json.loads(bad.read_text(encoding="utf-8"))
    document["page"]["entries"][0]["gameplay"]["card_type"] = "謎のタイプ"
    bad.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    result = normalize_tree(parsed, tmp_path / "out", real_glossary(), NullTranslator())
    report = build_report(result, "null", parsed)
    assert report["pages"]["failed"] == [f"batspi/{bad.name}"]
    (term,) = report["unmapped"]["closed"]
    assert (term["kind"], term["jp"], term["pages"]) == ("card_types", "謎のタイプ", 1)
    assert report["unmapped"]["warnings"] == []


def test_report_files_are_deterministic_and_outside_the_page_glob(tmp_path: Path) -> None:
    _, first = _fixture_run(tmp_path / "a")
    _, second = _fixture_run(tmp_path / "b")
    assert render_json(first) == render_json(second)
    assert render_markdown(first) == render_markdown(second)
    out = tmp_path / "a" / "normalized"
    write_report(out, first)
    assert (out / REPORT_JSON).read_text(encoding="utf-8") == render_json(first)
    assert (out / REPORT_MD).read_text(encoding="utf-8") == render_markdown(first)
    assert not list(out.glob("*/_report*"))
    assert json.loads(render_json(first)) == first


def test_markdown_lists_sections_and_empty_state(tmp_path: Path) -> None:
    _, report = _fixture_run(tmp_path, uncurated=True)
    text = render_markdown(report)
    assert text.startswith("# Normalize report\n")
    assert "## Unmapped, closed (errors) (0)\n\nNone." in text
    heading = f"## Uncurated (glossary row without a code) ({len(_fixture_families())})"
    assert heading in text
    assert "| names | " in text
    assert "## Failed pages" not in text


def test_headers_block_counts_and_orders_residues(tmp_path: Path) -> None:
    result, report = _fixture_run(tmp_path)
    headers = report["headers"]
    assert headers["composed"] == result.headers_composed > 0
    assert headers["uncomposed"] == sum(result.header_residues.values())
    counts = [r["effects"] for r in headers["residues"]]
    assert counts == sorted(counts, reverse=True)
    assert len(headers["residues"]) <= 10
    text = render_markdown(report)
    assert "## Headers" in text
    assert f"Composed: {headers['composed']}." in text
    assert "| Residue | Effects |" in text or not headers["residues"]


def test_markdown_lists_failed_pages() -> None:
    report = {
        "schema_version": "1.3.0",
        "engine": "null",
        "pages": {"written": 0, "failed": ["batspi/x.json"]},
        "unmapped": {"closed": [], "warnings": []},
        "uncurated": [],
        "headers": {"composed": 0, "uncomposed": 0, "residues": []},
        "translation": {
            c: {
                "distinct": 0,
                "from_glossary_or_batspi": 0,
                "chars_to_translate": 0,
                "machine": 0,
                "pending": 0,
                "failed": 0,
            }
            for c in ("families", "names", "products", "effects", "flavors", "conditions")
        }
        | {"texts": {"distinct": 0, "machine": 0, "pending": 0, "failed": 0}},
    }
    assert "- `batspi/x.json`" in render_markdown(report)


def test_second_run_report_is_byte_equal_and_makes_no_engine_calls(tmp_path: Path) -> None:
    parsed = tmp_path / "parsed"
    for name in card_fixture_names():
        write_parsed_fixture(parsed, name)
    engine = FakeEngine()
    cache = TranslationCache(tmp_path / "t.sqlite")
    texts = []
    for run in ("one", "two"):
        translator = CachedTranslator(engine, cache)
        result = normalize_tree(parsed, tmp_path / run, real_glossary(), translator)
        report = build_report(result, translator.name, parsed)
        write_report(tmp_path / run, report)
        texts.append((tmp_path / run / REPORT_JSON).read_text(encoding="utf-8"))
        if run == "one":
            assert engine.calls
            engine.calls.clear()
    assert engine.calls == []
    assert texts[0] == texts[1]


def test_markdown_escapes_table_cells() -> None:
    report = {
        "schema_version": "1.3.0",
        "engine": "null",
        "pages": {"written": 1, "failed": []},
        "unmapped": {
            "closed": [],
            "warnings": [
                {"kind": "fam|ilies", "jp": "a|b\nc", "pages": 1, "samples": ["http://x/?a|b"]}
            ],
        },
        "uncurated": [],
        "headers": {"composed": 0, "uncomposed": 0, "residues": []},
        "translation": {
            c: {
                "distinct": 0,
                "from_glossary_or_batspi": 0,
                "chars_to_translate": 0,
                "machine": 0,
                "pending": 0,
                "failed": 0,
            }
            for c in ("families", "names", "products", "effects", "flavors", "conditions")
        }
        | {"texts": {"distinct": 0, "machine": 0, "pending": 0, "failed": 0}},
    }
    assert "| fam\\|ilies | a\\|b c | 1 | http://x/?a\\|b |" in render_markdown(report)


def test_text_failures_counts_failed_over_distinct_texts() -> None:
    results = {
        "a": TranslationResult("A", "machine", "fake"),
        "b": TranslationResult(None, "failed", "fake"),
        "c": TranslationResult(None, "pending", "fake"),
    }
    result = TreeResult(0, (), (), text_translations=results)
    assert text_failures(result) == (1, 3)
    assert text_failures(TreeResult(0, (), ())) == (0, 0)


def test_text_rows_count_distinct_strings_and_union(tmp_path: Path) -> None:
    result, report = _fixture_run(tmp_path, engine=FakeEngine())
    tr = report["translation"]
    for category in ("effects", "flavors", "conditions"):
        requested = getattr(result.text_requests, category)
        assert tr[category]["distinct"] == len(requested)
        assert tr[category]["chars_to_translate"] == sum(len(t) for t in requested)
        assert tr[category]["from_glossary_or_batspi"] == 0
    texts = tr["texts"]
    assert texts["distinct"] == len(result.text_translations)
    assert texts["distinct"] <= sum(tr[c]["distinct"] for c in ("effects", "flavors", "conditions"))
    assert texts["machine"] + texts["failed"] == texts["distinct"]
    assert texts["failed_share"] == round(texts["failed"] / texts["distinct"], 4)
    assert texts["limit"] == 0.02
    md = render_markdown(report)
    assert "| Failed % |" in md
    assert "| total texts |" in md
    assert "| effects |" in md


def test_text_coverage_shares_a_string_used_in_two_fields() -> None:
    results = {
        "a": TranslationResult("A", "machine", "fake"),
        "b": TranslationResult(None, "failed", "fake"),
    }
    result = TreeResult(
        0,
        (),
        (),
        text_requests=TextRequests(effects=("a", "b"), flavors=("a",)),
        text_translations=results,
    )
    tr = text_coverage(result)
    assert tr["effects"]["failed"] == 1
    assert tr["flavors"]["machine"] == 1
    assert tr["texts"] == {
        "distinct": 2,
        "machine": 1,
        "pending": 0,
        "failed": 1,
        "failed_share": 0.5,
        "limit": 0.02,
    }
