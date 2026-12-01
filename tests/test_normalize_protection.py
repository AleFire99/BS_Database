"""The term protection config of ``bsdb normalize`` (#159)."""

import pytest
from fakes import ScriptedEngine
from golden_support import real_glossary

from bs_database.normalize.protection import (
    build_protection,
    card_name_map,
    symbol_glyphs,
    timings_map,
)
from bs_database.translate import ProtectedTranslator, SpanKind, TranslationResult


def _machine(text: str) -> TranslationResult:
    return TranslationResult(text, "machine", "fake")


def test_timings_map_strips_the_brackets_from_key_and_value() -> None:
    timings = timings_map(real_glossary())
    assert timings["自分のバースト発動後"] == "After you activate a Burst"
    assert all(not k.startswith("『") and not k.endswith("』") for k in timings)
    assert all(not v.startswith("『") and not v.endswith("』") for v in timings.values())


def test_timing_span_resolves_and_is_not_doubled() -> None:
    config = build_protection(real_glossary(), {})
    assert config.resolver.resolve(SpanKind.TIMING, "自分のバースト発動後") == (
        "After you activate a Burst"
    )
    engine = ScriptedEngine()
    out = ProtectedTranslator(engine, config.resolver, config.glyphs).translate(
        ["『自分のバースト発動後』、手札を1枚捨てる。"]
    )[0]
    assert out.status == "machine"
    assert out.text is not None
    assert "『After you activate a Burst』" in out.text
    assert "『『" not in out.text
    assert "』』" not in out.text


def test_glyphs_are_the_one_character_symbols() -> None:
    glyphs = symbol_glyphs(real_glossary())
    assert glyphs
    assert all(len(g) == 1 for g in glyphs)


def test_card_name_map_prefers_batspi_and_drops_failed_and_pending() -> None:
    machine = {
        "あ": _machine("Machine A"),
        "い": _machine("Machine I"),
        "う": TranslationResult(None, "failed", "fake"),
        "え": TranslationResult(None, "pending", "fake"),
    }
    assert card_name_map({"あ": "Batspi A"}, machine) == {"あ": "Batspi A", "い": "Machine I"}


def test_name_map_reaches_the_resolver() -> None:
    config = build_protection(real_glossary(), {"あああ": "Aaa"})
    assert config.resolver.resolve(SpanKind.NAME, "あああ") == "Aaa"


def test_missing_pykakasi_falls_back_to_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> None:
        raise ImportError("pykakasi")

    monkeypatch.setattr("bs_database.normalize.protection.kakasi_romaniser", boom)
    config = build_protection(real_glossary(), {})
    assert config.resolver.resolve(SpanKind.NAME, "ゼロ") == "ゼロ"
