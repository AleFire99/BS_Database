"""Deck-regulation facts: banned mark and card-text copy limits (#232)."""

import pytest

from bs_database.normalize.regulation import TextDeckLimit, is_banned, parse_text_deck_limit

UNLIMITED = TextDeckLimit("unlimited", None)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("このカードはデッキに何枚でも入れることができる。", UNLIMITED),
        ("[ミニーズ特攻隊]はデッキに何枚でも入れることができる。", UNLIMITED),
        ("このカードはデッキに、何枚でも入れられる。", UNLIMITED),
        ("このカードはデッキに20枚まで入れることができる。", TextDeckLimit("limited", 20)),
        ("このカードはデッキに５枚まで入れることができる。", TextDeckLimit("limited", 5)),
        ("このカードはデッキに十枚まで入れることができる。", TextDeckLimit("limited", 10)),
        ("このカードはデッキに二十九枚まで入れることができる。", TextDeckLimit("limited", 29)),
        ("このカードはデッキに1枚しか入れられない。", TextDeckLimit("limited", 1)),
        ("自分のデッキから3枚までを手札に加える。", None),
        ("自分の効果でデッキに戻すとき、3枚までを戻したものとして扱う。", None),
        ("このカードはデッキに入れられない。", TextDeckLimit("banned", 0)),
        ("相手はカードをデッキに入れられない。", None),
        ("", None),
    ],
)
def test_parse_text_deck_limit(text: str, expected: TextDeckLimit | None) -> None:
    assert parse_text_deck_limit([text]) == expected


def test_any_effect_text_counts() -> None:
    texts = ["【召喚時】コアを1個増やす。", "このカードはデッキに何枚でも入れることができる。"]
    assert parse_text_deck_limit(texts) == UNLIMITED
    assert parse_text_deck_limit([]) is None


def test_is_banned_is_exact() -> None:
    assert is_banned("禁止カード")
    assert not is_banned("制限カード")
    assert not is_banned("闇")
    assert not is_banned(None)
