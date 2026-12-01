import pytest

from bs_database.glossary import Entry, FamilyEntry, Glossary
from bs_database.translate.protect import (
    GlossaryResolver,
    Span,
    SpanKind,
    SpanPlan,
    kakasi_romaniser,
    plan_span,
    protect,
    render_plan,
    restore,
    span_pattern,
    split_sentences,
    validate,
)

PAT = span_pattern(["赤", "青"])


@pytest.mark.parametrize(
    ("text", "kind", "inner"),
    [
        ("【ダブルシンボル】", SpanKind.KEYWORD, "ダブルシンボル"),
        ("《契約煌臨》", SpanKind.GUILLEMET, "契約煌臨"),
        ("〔赤〕", SpanKind.QUALIFIER, "赤"),
        ("『アタック時』", SpanKind.TIMING, "アタック時"),
        ("「ミカド」", SpanKind.NAME, "ミカド"),
        ("系統：", SpanKind.FAMILY_LABEL, ""),
        ("赤青赤", SpanKind.SYMBOLS, "赤青赤"),
    ],
)
def test_each_class_is_masked(text: str, kind: SpanKind, inner: str) -> None:
    masked, spans = protect(f"あ{text}い", PAT)
    assert masked == "あ<k0/>い"
    assert spans == [Span(kind, text, inner)]


def test_numbering_restarts_per_line_and_spans_can_touch() -> None:
    assert protect("【A】「B」", PAT) == ("<k0/><k1/>", [_s("【A】"), _s("「B」")])
    assert protect("「C」", PAT)[0] == "<k0/>"


def test_nested_outer_wins() -> None:
    masked, spans = protect("【あ「い」う】え", PAT)
    assert masked == "<k0/>え"
    assert spans == [Span(SpanKind.KEYWORD, "【あ「い」う】", "あ「い」う")]


def test_single_glyph_is_not_masked_and_plain_text_untouched() -> None:
    assert protect("赤を得る", PAT) == ("赤を得る", [])
    assert protect("赤赤", PAT)[0] == "<k0/>"


def test_no_glyphs_pattern() -> None:
    assert protect("赤赤", span_pattern([])) == ("赤赤", [])


def _s(text: str) -> Span:
    return protect(text, PAT)[1][0]


SP2 = [_s("【A】"), _s("「B」")]


@pytest.mark.parametrize(
    ("out", "expected"),
    [
        ("Gain <k0/> and <k1/>.", "Gain <k0/> and <k1/>."),
        ("<k1/> then <k0/>", "<k1/> then <k0/>"),  # order is free
        ('Gain "<k0/>" and “ <k1/> ”.', "Gain <k0/> and <k1/>."),
        ("Gain 「<k0/>」 and <k1/>", "Gain <k0/> and <k1/>"),
        ("Gain < k0 / > and <k1/>", "Gain <k0/> and <k1/>"),
        ("It's <k0/> and <k1/>", "It's <k0/> and <k1/>"),
        ("'<k0/> and <k1/>", "'<k0/> and <k1/>"),  # asymmetric quote kept
        ("\"<k0/>' and <k1/>", "\"<k0/>' and <k1/>"),  # mismatched pair kept
    ],
)
def test_valid_lines(out: str, expected: str) -> None:
    assert validate(out, SP2) == expected


@pytest.mark.parametrize(
    "out",
    [
        "Gain <k0/> only",  # lost
        "<k0/> <k0/> <k1/>",  # duplicated
        "<k0/> <k1/> <k9/>",  # foreign
        "<k0/> <k1/> <k",  # garbled
        "<k0/> <k1/> />",  # garbled
        "",
        "   ",
    ],
)
def test_invalid_lines(out: str) -> None:
    assert validate(out, SP2) is None


def test_no_span_line() -> None:
    assert validate("Hello.", []) == "Hello."
    assert validate("Hello <k0/>", []) is None


# --- restore and resolver ---------------------------------------------------------------


def _entry(jp: str, en: str) -> Entry:
    return Entry(jp, jp, en, "")


def _glossary() -> Glossary:
    fam = FamilyEntry("悪魔契約", "akuma", "Demon Contract", "", (), False)
    return Glossary(
        entries={
            "keywords": (_entry("ダブルシンボル", "Double Symbol"), _entry("空", "")),
            "card_types": (_entry("スピリット", "Spirit"),),
            "families": (fam,),
            "symbols": (_entry("赤", "Red"), _entry("青", "Blue")),
        },
        legacy_family_aliases=(),
    )


def _resolver() -> GlossaryResolver:
    return GlossaryResolver(
        _glossary(),
        card_names={"ミカド": "Mikado"},
        timings={"アタック時": "When Attacking"},
        romanise=lambda jp: f"rom({jp})",
    )


@pytest.mark.parametrize(
    ("jp", "expected"),
    [
        ("【ダブルシンボル】", "【Double Symbol】"),
        ("【スピリット】", "【Spirit】"),
        ("【未知】", "【未知】"),  # unresolved keeps its Japanese
        ("【空】", "【空】"),  # empty English counts as unknown
        ("『アタック時』", "『When Attacking』"),
        ("《ダブルシンボル》", "《Double Symbol》"),
        ("〔スピリット〕", "〔Spirit〕"),
        ("「悪魔契約」", "「Demon Contract」"),
        ("「ミカド」", "「Mikado」"),
        ("「未登録」", "「rom(未登録)」"),
        ("系統：", "Family:"),
        ("赤青", "Red Blue"),
        ("赤黒", "赤黒"),
    ],
)
def test_restore_renders_each_class(jp: str, expected: str) -> None:
    masked, spans = protect(jp, span_pattern(["赤", "青", "黒"]))
    assert restore(masked, spans, _resolver()) == expected


def test_restore_puts_tokens_back_in_place() -> None:
    masked, spans = protect("【ダブルシンボル】を持つ「ミカド」", PAT)
    out = validate("Has <k1/> with <k0/>.", spans)
    assert out is not None
    assert restore(out, spans, _resolver()) == "Has 「Mikado」 with 【Double Symbol】."


def test_default_resolver_romanise_is_identity() -> None:
    r = GlossaryResolver(_glossary())
    assert r.resolve(SpanKind.NAME, "未登録") == "未登録"
    assert r.resolve(SpanKind.KEYWORD, "未知") is None


def test_pykakasi_romaniser() -> None:
    pytest.importorskip("pykakasi")
    romanise = kakasi_romaniser()
    assert romanise("ミカド") == "Mikado"
    assert romanise("ABC") == "ABC"


@pytest.mark.parametrize("jp", ["あ。い", "あ い", "あ　い", "あ" * 21])
def test_name_that_is_not_name_like_keeps_its_japanese(jp: str) -> None:
    r = _resolver()
    assert r.resolve(SpanKind.NAME, jp) is None
    assert r.fallbacks == 0
    masked, spans = protect(f"「{jp}」", PAT)
    assert restore(masked, spans, r) == f"「{jp}」"


def test_name_at_the_limit_is_romanised_and_counted() -> None:
    r = _resolver()
    assert r.resolve(SpanKind.NAME, "ア" * 20) == f"rom({'ア' * 20})"
    assert r.resolve(SpanKind.NAME, "ミカド") == "Mikado"  # name map: not a fallback
    assert r.fallbacks == 1


def test_split_sentences_ignores_the_stop_inside_a_span() -> None:
    assert split_sentences("「あ。い」を得る。次。", PAT) == ["「あ。い」を得る。", "次。"]
    assert split_sentences("あ。【い。う】", PAT) == ["あ。", "【い。う】"]
    assert split_sentences("あ", PAT) == ["あ"]
    assert split_sentences("", PAT) == []


def test_uppercase_token_is_not_accepted() -> None:
    assert validate("Gain <K0/>", [_s("【A】")]) is None


def test_family_label_gets_a_space_before_a_non_space() -> None:
    r = _resolver()
    masked, spans = protect("系統：「悪魔契約」", PAT)
    assert restore(masked, spans, r) == "Family: 「Demon Contract」"
    assert restore("<k0/> x", protect("系統：", PAT)[1], r) == "Family: x"
    assert restore("<k0/>", protect("系統：", PAT)[1], r) == "Family:"


# --- parameter spans (#167) -------------------------------------------------------------


def _param_resolver() -> GlossaryResolver:
    kw = {"ミラージュ": "Mirage", "チーム": "Team", "重装甲": "Heavy Armor", "強襲": "Assault"}
    kw |= {"転召": "Tribute", "転醒": "Rebirth", "召喚条件": "Summon Condition"}
    kw |= {
        "百華繚乱": "Hundred Flowers in Bloom",
        "アブソリューツ": "Absoluts",
        "ルミナス": "Luminous",
    }
    sym = {"赤": "Red", "緑": "Green", "青": "Blue", "紫": "Purple"}
    g = Glossary(
        entries={
            "keywords": tuple(_entry(k, v) for k, v in kw.items()),
            "symbols": tuple(_entry(k, v) for k, v in sym.items()),
        },
        legacy_family_aliases=(),
    )
    return GlossaryResolver(g, romanise=lambda jp: f"rom({jp})")


def _plan(jp: str) -> SpanPlan | None:
    _, spans = protect(jp, PAT)
    return plan_span(spans[0], _param_resolver())


@pytest.mark.parametrize(
    ("jp", "template", "nested"),
    [
        (
            "【ミラージュ：コスト4(2)(このカードは手札からセットできる)】",
            "【Mirage: Cost 4(2) ({0})】",
            ("このカードは手札からセットできる",),
        ),
        (
            "【ミラージュ：コスト4(紫2青1)(このカードは手札からセットできる)】",
            "【Mirage: Cost 4(Purple 2 Blue 1) ({0})】",
            ("このカードは手札からセットできる",),
        ),
        ("【チーム：百華繚乱/アブソリューツ】", "【Team: Hundred Flowers in Bloom/Absoluts】", ()),
        ("【重装甲：緑/青】", "【Heavy Armor: Green/Blue】", ()),
        ("【強襲：1】", "【Assault: 1】", ()),
        ("【コスト4(3)】", "【Cost 4(3)】", ()),
        ("【コスト2(紫1)】", "【Cost 2(Purple 1)】", ()),
        ("【転召：コスト5以上/ボイド】", "【Tribute: {0}】", ("コスト5以上/ボイド",)),
        (
            "《転醒：自分のカウント3以上(転醒は同時に使えない)》",
            "《Rebirth: {0} ({1})》",
            ("自分のカウント3以上", "転醒は同時に使えない"),
        ),
        ("【召喚条件：自分のライフ2以上】", "【Summon Condition: {0}】", ("自分のライフ2以上",)),
        ("「あ。い」", "「{0}」", ("あ。い",)),
        ("「相手へのデッキ破棄効果」", "「{0}」", ("相手へのデッキ破棄効果",)),
        ("〔ターンに1回：同名〕", "〔{0}〕", ("ターンに1回：同名",)),
        ("【ミラージュ：「ミカド」＆コスト7】", "【Mirage: {0}】", ("「ミカド」＆コスト7",)),
        ("【ミラージュ：「ミカド」】", "【Mirage: 「rom(ミカド)」】", ()),
        ("【重装甲：条件《神シンボル》】", "【Heavy Armor: {0}】", ("条件《神シンボル》",)),
    ],
)
def test_plan_span(jp: str, template: str, nested: tuple[str, ...]) -> None:
    plan = _plan(jp)
    assert plan is not None
    assert (plan.template, plan.nested) == (template, nested)


@pytest.mark.parametrize(
    "jp",
    [
        "【アクセル】",  # bare, unknown
        "【未知：1】",  # unknown head
        "《未知：1》",
        "【ミラージュ：】",  # no arguments
        "【コスト4(未知)】",  # cost group that is not a number or glyphs
        "〔(あ〕",  # unbalanced qualifier
        "『アタック時』",  # not a bracket class with parameters
    ],
)
def test_plan_span_leaves_the_japanese(jp: str) -> None:
    assert _plan(jp) is None


def test_unbalanced_argument_stays_japanese_with_the_head_resolved() -> None:
    plan = _plan("【強襲：相手の【神技】")
    assert plan is not None
    assert plan.template == "【Assault: 相手の【神技】"
    assert plan.nested == ()


def test_same_nested_text_is_one_slot() -> None:
    plan = _plan("【ミラージュ：あ(あ)】")
    assert plan is not None
    assert (plan.template, plan.nested) == ("【Mirage: {0} ({0})】", ("あ",))


def test_render_plan_fills_slots_and_keeps_the_japanese_when_missing() -> None:
    plan = _plan("《転醒：自分のカウント3以上(転醒は同時に使えない)》")
    assert plan is not None
    assert (
        render_plan(plan, {"転醒は同時に使えない": "No"}) == "《Rebirth: 自分のカウント3以上 (No)》"
    )


@pytest.mark.parametrize(
    ("jp", "template", "nested"),
    [
        ("〔コスト3以上(このカード)〕", "〔{0}〕", ("コスト3以上(このカード)",)),
        ("【転召：ボイド/トラッシュ】", "【Tribute: {0}】", ("ボイド/トラッシュ",)),
        ("【チーム：A/B】", "【Team: rom(A)/rom(B)】", ()),
        ("【チーム：ルミナス】", "【Team: Luminous】", ()),
        ("【チーム：ルミナス/ZZ】", "【Team: Luminous/rom(ZZ)】", ()),
        ("【重装甲：緑/青】", "【Heavy Armor: Green/Blue】", ()),
    ],
)
def test_cost_qualifier_fallback_and_name_lists_only_for_team(
    jp: str, template: str, nested: tuple[str, ...]
) -> None:
    plan = _plan(jp)
    assert plan is not None
    assert (plan.template, plan.nested) == (template, nested)


def test_cost_keyword_that_is_not_a_cost_stays_japanese() -> None:
    assert _plan("【コスト3以上(このカード)】") is None


def test_team_names_from_keywords_do_not_count_as_fallbacks() -> None:
    r = _param_resolver()
    for jp in ("【チーム：百華繚乱/アブソリューツ】", "【チーム：ルミナス】"):
        assert plan_span(protect(jp, PAT)[1][0], r) is not None
    assert r.fallbacks == 0
    assert plan_span(protect("【チーム：未知】", PAT)[1][0], r) is not None
    assert r.fallbacks == 1
