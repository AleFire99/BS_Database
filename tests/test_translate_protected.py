import logging
import random
import re
from pathlib import Path

import pytest
from fakes import ScriptedEngine

from bs_database.glossary import Entry, Glossary
from bs_database.translate.protect import GlossaryResolver, protect, span_pattern
from bs_database.translate.protected import PROTECTION_VERSION, ProtectedTranslator
from bs_database.translate.types import Translator

GLYPHS = ["赤", "青"]


def _resolver() -> GlossaryResolver:
    g = Glossary(
        entries={
            "keywords": (Entry("ダブルシンボル", "ds", "Double Symbol", ""),),
            "symbols": (Entry("赤", "red", "Red", ""), Entry("青", "blue", "Blue", "")),
        },
        legacy_family_aliases=(),
    )
    return GlossaryResolver(g, card_names={"ミカド": "Mikado"})


def _make(engine: ScriptedEngine, *, retry: bool = True) -> ProtectedTranslator:
    return ProtectedTranslator(engine, _resolver(), GLYPHS, retry=retry)


def test_name_and_pair_check() -> None:
    t = _make(ScriptedEngine())
    assert t.name == f"scripted+prot{PROTECTION_VERSION}" == "scripted+prot3"
    with pytest.raises(ValueError, match="unsupported"):
        t.translate(["a"], src="jp", tgt="jp")


def test_multi_line_field_is_one_engine_call_and_rejoined() -> None:
    e = ScriptedEngine({"<k0/>を持つ": "Has <k0/>", "二行目": "Second line"})
    out = _make(e).translate(["【ダブルシンボル】を持つ\n二行目", "二行目"])
    assert e.calls == [["<k0/>を持つ", "二行目", "二行目"]]
    assert [(r.text, r.status, r.engine) for r in out] == [
        ("Has 【Double Symbol】\nSecond line", "machine", "scripted+prot3"),
        ("Second line", "machine", "scripted+prot3"),
    ]


def test_blank_texts_are_pending_and_never_sent() -> None:
    e = ScriptedEngine({"あ": "A"})
    out = _make(e).translate(["", "  \n ", "あ"])
    assert [r.status for r in out] == ["pending", "pending", "machine"]
    assert e.calls == [["あ"]]
    assert _make(e).translate([""])[0].status == "pending"
    assert e.calls == [["あ"]]  # nothing sent for an all-blank call


def test_blank_inner_line_is_kept() -> None:
    e = ScriptedEngine({"あ": "A", "い": "B"})
    assert _make(e).translate(["あ\n\nい"])[0].text == "A\n\nB"


def test_bad_line_fails_the_whole_field() -> None:
    e = ScriptedEngine({"<k0/>あ": "lost the token", "い": "fine"})
    out = _make(e).translate(["【ダブルシンボル】あ\nい", "い"])
    assert (out[0].text, out[0].status) == (None, "failed")
    assert out[1].text == "fine"
    assert len(e.calls) == 1  # single sentence: nothing to retry, no second call


def test_retry_splits_on_the_sentence_stop() -> None:
    e = ScriptedEngine(
        {
            "<k0/>を得る。<k1/>が出る。": "garbled <k0",
            "<k0/>を得る。": "Gain <k0/>.",
            "<k0/>が出る。": "<k0/> appears.",
        }
    )
    out = _make(e).translate(["【ダブルシンボル】を得る。「ミカド」が出る。"])
    assert e.calls[1] == ["<k0/>を得る。", "<k0/>が出る。"]
    assert out[0].text == "Gain 【Double Symbol】. 「Mikado」 appears."
    assert out[0].status == "machine"


def test_retry_that_still_fails_fails_the_field() -> None:
    e = ScriptedEngine({"<k0/>あ。い。": "x", "<k0/>あ。": "x", "い。": "ok."})
    out = _make(e).translate(["【ダブルシンボル】あ。い。"])
    assert out[0].status == "failed"
    assert len(e.calls) == 2


def test_retry_can_be_off() -> None:
    e = ScriptedEngine({"あ。い。": None})
    assert _make(e, retry=False).translate(["あ。い。"])[0].status == "failed"
    assert len(e.calls) == 1


def test_engine_failure_is_failed_and_retried_by_sentence() -> None:
    e = ScriptedEngine({"あ。い。": None, "あ。": "A.", "い。": "B."})
    assert _make(e).translate(["あ。い。"])[0].text == "A. B."
    assert _make(ScriptedEngine({"あ": None})).translate(["あ"])[0].status == "failed"


def test_engine_pending_gives_pending_without_retry() -> None:
    e = ScriptedEngine(pending=frozenset({"あ。い。"}))
    assert _make(e).translate(["あ。い。"])[0].status == "pending"
    assert len(e.calls) == 1


def test_pending_sentence_after_retry_gives_pending() -> None:
    e = ScriptedEngine({"あ。い。": None}, pending=frozenset({"い。"}))
    assert _make(e).translate(["あ。い。"])[0].status == "pending"


def test_failed_beats_pending_in_a_field() -> None:
    e = ScriptedEngine({"あ": None}, pending=frozenset({"い"}))
    assert _make(e).translate(["あ\nい"])[0].status == "failed"


def test_order_and_length_are_preserved_and_unresolved_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    e = ScriptedEngine(
        {"あ": "A", "<k0/>い": "<k0/> i", "<k0/>う": "<k0/> u", "え": "E"},
    )
    texts = ["あ", "", "【未知】い", "赤青う", "え"]
    with caplog.at_level(logging.INFO):
        out = _make(e).translate(texts)
    assert [r.text for r in out] == ["A", None, "【未知】 i", "Red Blue u", "E"]
    assert "unresolved=1" in caplog.text


def test_cache_below_protection(tmp_path: Path) -> None:
    from bs_database.translate.cache import TranslationCache
    from bs_database.translate.cached import CachedTranslator

    e = ScriptedEngine({"<k0/>を得る": "Gain <k0/>"})
    cache = TranslationCache(tmp_path / "c.sqlite")
    t = ProtectedTranslator(CachedTranslator(e, cache), _resolver(), GLYPHS)
    first = t.translate(["【ダブルシンボル】を得る"])
    assert first[0].text == "Gain 【Double Symbol】"
    assert first[0].engine == "scripted+prot3"
    assert len(e.calls) == 1
    # a glossary edit applies without an engine call
    g = Glossary(
        entries={"keywords": (Entry("ダブルシンボル", "ds", "Twin Symbol", ""),)},
        legacy_family_aliases=(),
    )
    t2 = ProtectedTranslator(CachedTranslator(e, cache), GlossaryResolver(g), GLYPHS)
    assert t2.translate(["【ダブルシンボル】を得る"])[0].text == "Gain 【Twin Symbol】"
    assert len(e.calls) == 1
    # a different masking rule (no glyph run) changes the masked text: cache miss
    t3 = ProtectedTranslator(CachedTranslator(e, cache), _resolver(), [])
    t3.translate(["【ダブルシンボル】を得る赤青"])
    assert len(e.calls) == 2


def test_round_trip_property() -> None:
    rng = random.Random(156)
    spans = {
        "【ダブルシンボル】": "【Double Symbol】",
        "「ミカド」": "「Mikado」",
        "系統：": "Family:",
        "赤青": "Red Blue",
        "【未知】": "【未知】",
    }
    fillers = ["あ", "いう", "。", "abc", " "]
    cases = []
    for _ in range(500):
        parts: list[str] = []
        for _ in range(rng.randint(1, 8)):
            piece = rng.choice([*spans, *fillers])
            if piece == "赤青" and parts[-1:] == ["赤青"]:
                piece = "あ"  # two runs side by side would merge into one
            parts.append(piece)
        expected = "".join(spans.get(p, p) for p in parts)
        expected = re.sub(r"Family:(?=\S)", "Family: ", expected)  # a space before what follows
        cases.append(("".join(parts), expected))
    texts = [c[0] for c in cases]
    # the engine returns "ok " + the masked line: tokens intact, and Latin so no case is
    # failed by the identical-text guard; every restored text is checked
    script = {
        protect(t, span_pattern(GLYPHS))[0]: "ok " + protect(t, span_pattern(GLYPHS))[0]
        for t in texts
    }
    out = _make(ScriptedEngine(script)).translate(texts)
    for (src, expected), r in zip(cases, out, strict=True):
        if src.strip():
            assert (r.status, r.text) == ("machine", ("ok " + expected).strip()), src


def test_golden_effect_text() -> None:
    src = (
        "【アタック時】赤青を支払う：「ミカド」を手札に加える。\n"
        "系統：「悪魔契約」を持つスピリット\n"
        "【ダブルシンボル】"
    )
    engine = ScriptedEngine(
        {
            "<k0/><k1/>を支払う：<k2/>を手札に加える。": "<k0/> Pay <k1/>: add <k2/> to your hand.",
            "<k0/><k1/>を持つスピリット": "A spirit with <k1/> <k0/>",
            "<k0/>": "<k0/>",
        }
    )
    out = _make(engine).translate([src])[0]
    assert out.text == (
        "【アタック時】 Pay Red Blue: add 「Mikado」 to your hand.\n"
        "A spirit with 「悪魔契約」 Family:\n"
        "【Double Symbol】"
    )


def test_retry_does_not_split_inside_a_span() -> None:
    e = ScriptedEngine(
        {
            "<k0/>を得る。次。": "bad <k",
            "<k0/>を得る。": "Gain <k0/>.",
            "次。": "Next.",
        }
    )
    out = _make(e).translate(["「あ。い」を得る。次。"])
    assert e.calls[1] == ["<k0/>を得る。", "次。"]
    assert out[0].text == "Gain 「rom」. Next.".replace("rom", "あ。い")


def test_romanised_fallback_is_counted_as_unresolved(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        out = _make(ScriptedEngine({"<k0/>を得る": "Gain <k0/>"})).translate(
            ["「未登録」を得る", "「ミカド」を得る"]
        )
    assert [r.text for r in out] == ["Gain 「未登録」", "Gain 「Mikado」"]
    assert "unresolved=1" in caplog.text


def _mutations(masked: str, n: int, rng: random.Random) -> list[tuple[str, str]]:
    """(mutated output, expected status) for one echoed masked line with ``n`` tokens."""
    tok = [f"<k{i}/>" for i in range(n)]
    out = [
        (masked.replace(tok[0], "", 1), "failed"),  # drop
        (masked + " " + tok[rng.randrange(n)], "failed"),  # duplicate
        (masked + f" <k{n + rng.randint(0, 5)}/>", "failed"),  # foreign index
        (masked + " <k", "failed"),  # stray marker
        (masked.replace(tok[0], "<K0/>", 1), "failed"),  # uppercase
    ]
    if n > 1:
        swapped = masked.replace(tok[0], "@@").replace(tok[1], tok[0]).replace("@@", tok[1])
        out.append((swapped, "machine"))  # reorder is allowed
    return out


def test_mutation_fuzz_never_yields_garbled_text() -> None:
    rng = random.Random(156)
    names = ["【ダブルシンボル】", "「ミカド」", "系統：", "赤青"]
    for _ in range(200):
        n = rng.randint(1, 4)
        picks = [rng.choice(names) for _ in range(n)]
        src = "あ".join(picks) + "い"
        masked, spans = protect(src, span_pattern(GLYPHS))
        if len(spans) != n:  # adjacent glyph runs merged
            continue
        for mutated, status in _mutations(masked, n, rng):
            out = _make(ScriptedEngine({masked: mutated}), retry=False).translate([src])[0]
            assert out.status == status, (src, mutated)
            if status == "failed":
                assert out.text is None
            else:
                assert out.text is not None
                assert "<k" not in out.text and "<K" not in out.text


def test_mixed_batch_maps_every_field_to_its_result() -> None:
    e = ScriptedEngine({"<k0/>悪い": "no token", "良い": "Good", "二": "Two", "一": "One"})
    texts = [
        "一\n\n二",  # blank line inside
        "",  # empty field
        "【ダブルシンボル】悪い\n良い",  # bad line in the middle of the batch
        "良い",
        "   ",
        "一",
    ]
    out = _make(e).translate(texts)
    assert [(r.status, r.text) for r in out] == [
        ("machine", "One\n\nTwo"),
        ("pending", None),
        ("failed", None),
        ("machine", "Good"),
        ("pending", None),
        ("machine", "One"),
    ]
    assert e.calls == [["一", "二", "<k0/>悪い", "良い", "良い", "一"]]


# --- parameter spans and nested segments (#167) -----------------------------------------

MIRAGE = "【ミラージュ：コスト4(2)(このカードは手札からセットできる)】"
SET = "このカードは手札からセットできる"


def _param_make(engine: Translator) -> ProtectedTranslator:
    g = Glossary(
        entries={
            "keywords": (
                Entry("ミラージュ", "m", "Mirage", ""),
                Entry("転醒", "r", "Rebirth", ""),
                Entry("ダブルシンボル", "d", "Double Symbol", ""),
            ),
            "symbols": (Entry("赤", "red", "Red", ""), Entry("青", "blue", "Blue", "")),
        },
        legacy_family_aliases=(),
    )
    return ProtectedTranslator(engine, GlossaryResolver(g), GLYPHS)


def test_nested_segment_is_translated_in_the_same_single_call() -> None:
    e = ScriptedEngine({"<k0/>を得る": "Gain <k0/>", SET: "You can set this card from your hand."})
    [r] = _param_make(e).translate([f"{MIRAGE}を得る"])
    assert r.text == "Gain 【Mirage: Cost 4(2) (You can set this card from your hand)】"
    assert r.status == "machine"
    assert e.calls == [["<k0/>を得る", SET]]


def test_same_nested_text_is_sent_once() -> None:
    e = ScriptedEngine({SET: "Set it."})
    _param_make(e).translate([MIRAGE, f"{MIRAGE}\n{MIRAGE}"])
    assert [t for call in e.calls for t in call].count(SET) == 1
    assert len(e.calls) == 1


@pytest.mark.parametrize("how", ["bad", "pending"])
def test_bad_or_pending_nested_keeps_the_japanese_and_never_fails_the_field(
    how: str, caplog: pytest.LogCaptureFixture
) -> None:
    e = ScriptedEngine({SET: None}) if how == "bad" else ScriptedEngine(pending=frozenset({SET}))
    with caplog.at_level(logging.INFO, logger="bs_database.translate.protected"):
        [r] = _param_make(e).translate([MIRAGE])
    assert (r.text, r.status) == (f"【Mirage: Cost 4(2) ({SET})】", "machine")
    assert "failed=0 unresolved=1" in caplog.text


def test_nested_text_loses_its_trailing_stop_and_spans_inside_resolve() -> None:
    e = ScriptedEngine({"自分のカウント3以上": "Count 3 or more.", "転醒は<k0/>": "Not <k0/>."})
    [r] = _param_make(e).translate(["【転醒：自分のカウント3以上(転醒は《転醒》)】"])
    assert r.text == "【Rebirth: Count 3 or more (Not 《Rebirth》)】"


def test_qualifier_with_an_unknown_head_is_one_nested_segment() -> None:
    e = ScriptedEngine({"ターンに1回：同名": "Once per turn: same name"})
    [r] = _param_make(e).translate(["〔ターンに1回：同名〕"])
    assert r.text == "〔Once per turn: same name〕"


def test_bad_line_still_fails_the_field_with_a_plan() -> None:
    e = ScriptedEngine({"<k0/>を得る": "Gain"})
    [r] = _param_make(e).translate([f"{MIRAGE}を得る"])
    assert r.status == "failed"


def test_nested_text_is_cached_below_protection_and_glossary_edits_apply(tmp_path: Path) -> None:
    from bs_database.translate.cache import TranslationCache
    from bs_database.translate.cached import CachedTranslator

    inner = ScriptedEngine({"<k0/>": "<k0/>", SET: "Set it."})
    cached = CachedTranslator(inner, TranslationCache(tmp_path / "t.db"))
    first = _param_make(cached).translate([MIRAGE])
    again = _param_make(cached).translate([MIRAGE])
    assert first == again
    assert len(inner.calls) == 1
    assert first[0].text == "【Mirage: Cost 4(2) (Set it)】"


def test_field_whose_english_is_its_japanese_fails() -> None:
    e = ScriptedEngine()  # echo
    out = _param_make(e).translate(["【アクセル】", "あ", "いう。"])
    assert [r.status for r in out] == ["failed"] * 3


def test_no_latin_in_the_result_fails_even_if_it_changed() -> None:
    out = _param_make(ScriptedEngine({"あ": "い"})).translate(["あ"])
    assert out[0].status == "failed"


def test_latin_source_that_comes_back_as_it_was_is_machine() -> None:
    out = _param_make(ScriptedEngine()).translate(["WILLE", "ELS 2"])
    assert [(r.status, r.text) for r in out] == [("machine", "WILLE"), ("machine", "ELS 2")]


def test_parameter_span_alone_is_machine_with_latin() -> None:
    e = ScriptedEngine({SET: "Set it."})
    [r] = _param_make(e).translate([MIRAGE])
    assert (r.status, r.text) == ("machine", "【Mirage: Cost 4(2) (Set it)】")


_PARAM_SPANS = {
    MIRAGE: "【Mirage: Cost 4(2) (Set it)】",
    "【ミラージュ：コスト4(赤2青1)(このカードは手札からセットできる)】": (
        "【Mirage: Cost 4(Red 2 Blue 1) (Set it)】"
    ),
    "【コスト4(3)】": "【Cost 4(3)】",
    "【転醒：自分のカウント3以上(転醒は同時に使えない)】": "【Rebirth: Count 3+ (No)】",
    "〔ターンに1回：同名〕": "〔Once per turn〕",
    "【ミラージュ：1】": "【Mirage: 1】",
    "【ダブルシンボル】": "【Double Symbol】",
}
_NESTED = {
    SET: "Set it.",
    "自分のカウント3以上": "Count 3+.",
    "転醒は同時に使えない": "No",
    "ターンに1回：同名": "Once per turn.",
}


def test_round_trip_property_with_parameter_spans() -> None:
    rng = random.Random(167)
    cases = []
    for _ in range(300):
        parts = [rng.choice([*_PARAM_SPANS, " and ", " x "]) for _ in range(rng.randint(1, 6))]
        src = "".join(parts)
        expected = "".join(_PARAM_SPANS.get(p, p) for p in parts)
        cases.append((src, expected))
    # the engine echoes the masked lines (tokens and ASCII only) and translates the segments
    e = ScriptedEngine(dict(_NESTED))
    out = _param_make(e).translate([c[0] for c in cases])
    for (src, expected), r in zip(cases, out, strict=True):
        assert (r.status, r.text) == ("machine", expected.strip()), src
        assert r.text is not None
        assert "<k" not in r.text
        assert not re.search("[぀-ヿ一-鿿]", r.text), src  # no Japanese outside the fallbacks
    assert len(e.calls) == 1


def test_mutation_fuzz_with_parameter_spans_keeps_nested_text_clean() -> None:
    rng = random.Random(1167)
    for _ in range(100):
        picks = [rng.choice(list(_PARAM_SPANS)) for _ in range(rng.randint(1, 3))]
        src = " and ".join(picks)
        masked, spans = protect(src, span_pattern(GLYPHS))
        for mutated, status in _mutations(masked, len(spans), rng):
            e = ScriptedEngine({**_NESTED, masked: mutated})
            out = _param_make(e).translate([src])[0]
            assert out.status == status, (src, mutated)
            if status == "machine":
                assert out.text is not None
                assert "<k" not in out.text and "<K" not in out.text


def test_golden_effect_text_with_parameter_spans() -> None:
    src = f"{MIRAGE}\n【アタック時】【強襲：1】を得る。\n〔ターンに1回：同名〕"
    engine = ScriptedEngine(
        {
            "<k0/>": "<k0/>",
            "<k0/><k1/>を得る。": "Gain <k1/> on <k0/>.",
            SET: "You can set this card from your hand.",
            "ターンに1回：同名": "Once per turn: same name.",
        }
    )
    out = _param_make(engine).translate([src])[0]
    assert out.text == (
        "【Mirage: Cost 4(2) (You can set this card from your hand)】\n"
        "Gain 【強襲：1】 on 【アタック時】.\n"
        "〔Once per turn: same name〕"
    )
    assert out.status == "machine"
    assert len(engine.calls) == 1


def test_japanese_detection_of_the_guard() -> None:
    echo = _param_make(ScriptedEngine())
    # a dot between Latin letters is not Japanese: a name comes back as it was
    assert echo.translate(["BS・ELS"])[0].status == "machine"
    # half-width katakana, the long vowel mark and kanji repeat mark are Japanese
    assert echo.translate(["ｱｸｾﾙ"])[0].status == "failed"
    assert echo.translate(["ー"])[0].status == "failed"
    assert echo.translate(["々"])[0].status == "failed"


def test_quote_that_is_not_a_name_is_translated_inside_its_brackets() -> None:
    e = ScriptedEngine(
        {"<k0/>": "<k0/>", "アプロディーテは何をしようとしてるのかしら。": "What is she up to."}
    )
    out = _make(e).translate(["「アプロディーテは何をしようとしてるのかしら。」"])
    assert out[0].status == "machine"
    assert out[0].text == "「What is she up to」"
    assert e.calls[0] == ["<k0/>", "アプロディーテは何をしようとしてるのかしら。"]


def test_short_name_still_goes_through_the_name_rule(caplog: pytest.LogCaptureFixture) -> None:
    e = ScriptedEngine({"<k0/>を得る": "Gain <k0/>"})
    with caplog.at_level(logging.INFO):
        out = _make(e).translate(["「ミカド」を得る"])
    assert out[0].text == "Gain 「Mikado」"
    assert e.calls == [["<k0/>を得る"]]  # no nested segment


def test_failed_nested_quote_keeps_its_japanese_and_does_not_fail_the_field(
    caplog: pytest.LogCaptureFixture,
) -> None:
    jp = "あいう。えお"
    e = ScriptedEngine({"<k0/>を得る": "Gain <k0/>", jp: None})
    with caplog.at_level(logging.INFO):
        out = _make(e).translate([f"「{jp}」を得る"])
    assert out[0].status == "machine"
    assert out[0].text == f"Gain 「{jp}」"
    assert "unresolved=1" in caplog.text


def test_hiragana_quote_is_rule_text_not_a_name(caplog: pytest.LogCaptureFixture) -> None:
    e = ScriptedEngine(
        {"<k0/>を得る": "Gain <k0/>", "相手へのデッキ破棄効果": "deck discard effect"}
    )
    with caplog.at_level(logging.INFO):
        out = _make(e).translate(["「相手へのデッキ破棄効果」を得る"])
    assert out[0].text == "Gain 「deck discard effect」"
    assert "unresolved=0" in caplog.text


def test_katakana_quote_is_still_romanised() -> None:
    out = _make(ScriptedEngine({"<k0/>を得る": "Gain <k0/>"})).translate(["「ゼロ」を得る"])
    assert out[0].text == "Gain 「ゼロ」"  # identity romaniser in the test resolver


def test_hiragana_name_in_the_card_name_map_resolves() -> None:
    g = Glossary(entries={}, legacy_family_aliases=())
    r = GlossaryResolver(g, card_names={"ぽわぽわプリリン": "Powapowa Pririn"})
    t = ProtectedTranslator(ScriptedEngine({"<k0/>を得る": "Gain <k0/>"}), r, GLYPHS)
    assert t.translate(["「ぽわぽわプリリン」を得る"])[0].text == "Gain 「Powapowa Pririn」"
