"""Shared fakes: a fake clock and a fake batspi.com that serves the cached fixtures."""

import functools
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

import pytest

from bs_database.ingest.http import HttpClient, HttpResponse
from bs_database.parsers.batspi.card import parse_card_page
from bs_database.parsers.batspi.index import parse_index
from bs_database.settings import Settings
from bs_database.translate.types import Lang, TranslationResult

HTML_DIR = Path(__file__).parent / "fixtures" / "html"
MANIFEST: dict[str, dict[str, object]] = json.loads(
    (HTML_DIR / "fixtures.json").read_text(encoding="utf-8")
)
ROBOTS_URL = "https://batspi.com/robots.txt"
# batspi.com robots.txt as fetched on 2026-11-14 (docs/sources/batspi.md, "Robots policy").
ROBOTS = """User-agent: *
Disallow: /index.php?%E3%82%AB%E3%83%BC%E3%83%89%E6%83%85%E5%A0%B1%E7%B5%9E%E8%BE%BC%E3%81%BF&
Disallow: /?
Disallow: /index.php/
"""


def fixture_url(name: str) -> str:
    """The URL of a fixture file, e.g. ``fixture_url("set.html")``."""
    return str(MANIFEST[name]["url"])


class Killed(BaseException):
    """Simulates the process being killed: not an ``Exception``, nothing catches it."""


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeSite:
    """A transport serving the fixture pages by URL.

    ``unmapped``: what a URL without a fixture returns, ``"404"`` or ``"fallback"`` (the
    ``card_spirit`` page, so that every card link resolves). ``pages`` and ``overrides`` can be
    edited between runs. ``calls`` lists ``(time, url)`` of every served request;
    ``kill_after`` raises ``Killed`` instead of serving the call after that many.
    """

    def __init__(
        self,
        clock: FakeClock,
        *,
        unmapped: Literal["404", "fallback"] = "404",
        kill_after: int | None = None,
    ) -> None:
        self._clock = clock
        self.unmapped = unmapped
        self.kill_after = kill_after
        self.pages: dict[str, bytes] = {ROBOTS_URL: ROBOTS.encode()}
        for name, meta in MANIFEST.items():
            if name.endswith(".html"):
                self.pages[str(meta["url"])] = (HTML_DIR / name).read_bytes()
        self.overrides: dict[str, HttpResponse] = {}
        self.calls: list[tuple[float, str]] = []

    def get(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse:
        if self.kill_after is not None and len(self.calls) >= self.kill_after:
            raise Killed
        self.calls.append((self._clock.monotonic(), url))
        if url in self.overrides:
            return self.overrides[url]
        if url in self.pages:
            return HttpResponse(200, {}, self.pages[url])
        if self.unmapped == "fallback":
            return HttpResponse(200, {}, self.pages[fixture_url("card_spirit.html")])
        return HttpResponse(404, {}, b"not found")

    def head(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse:
        raise AssertionError("HEAD is not used here")

    def urls(self) -> list[str]:
        return [url for _, url in self.calls]


def make_client(settings: Settings, site: FakeSite, clock: FakeClock) -> HttpClient:
    return HttpClient(settings, transport=site, clock=clock)


# Pure parsers memoised across tests: the same fixture HTML is parsed hundreds of times otherwise.
_CACHED_CARD = functools.cache(parse_card_page)
_CACHED_INDEX = functools.cache(parse_index)


def memoise_parsers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the pipeline use memoised (identical) card and index parsers."""
    monkeypatch.setattr("bs_database.ingest.pipeline.parse_card_page", _CACHED_CARD)
    monkeypatch.setattr("bs_database.ingest.pipeline.parse_index", _CACHED_INDEX)


class FakeEngine:
    """A translator that upper-cases and records every call; ``fail`` texts come back failed."""

    name = "fake"

    def __init__(self, fail: frozenset[str] = frozenset()) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail

    def translate(
        self, texts: Sequence[str], *, src: Lang = "jp", tgt: Lang = "en"
    ) -> list[TranslationResult]:
        self.calls.append(list(texts))
        return [
            TranslationResult(None, "failed", self.name)
            if t in self.fail
            else TranslationResult(f"<{t}>", "machine", self.name)
            for t in texts
        ]


class FakeSP:
    """A fake SentencePiece model: pieces are the characters; decode joins them."""

    def encode(self, text: str, out_type: type[str]) -> list[str]:
        return list(text)

    def decode(self, pieces: list[str]) -> str:
        return "".join(pieces)


class _FakeHyp:
    def __init__(self, hypotheses: list[list[str]]) -> None:
        self.hypotheses = hypotheses


class FakeCT2:
    """A fake CTranslate2 translator: upper-cases the pieces; records each call's options.

    ``fail_on`` raises for a batch containing that piece list; ``hypotheses`` is how many
    hypotheses each result carries.
    """

    def __init__(self, *, fail_on: list[str] | None = None, hypotheses: int = 1) -> None:
        self.calls: list[tuple[list[list[str]], dict[str, Any]]] = []
        self.fail_on = fail_on
        self.hypotheses = hypotheses

    def translate_batch(self, source: list[list[str]], **options: Any) -> list[_FakeHyp]:
        self.calls.append((source, options))
        if self.fail_on is not None and self.fail_on in source:
            raise RuntimeError("boom")
        return [_FakeHyp([[p.upper() for p in s]] * self.hypotheses) for s in source]


class ScriptedEngine:
    """A translator that answers from ``script`` (text -> output), else echoes the text.

    A script value of ``None`` makes that text ``failed``; ``pending`` texts come back
    ``pending``. Every call is recorded in ``calls``.
    """

    name = "scripted"

    def __init__(
        self,
        script: Mapping[str, str | None] | None = None,
        pending: frozenset[str] = frozenset(),
    ) -> None:
        self.script = dict(script or {})
        self.pending = pending
        self.calls: list[list[str]] = []

    def translate(
        self, texts: Sequence[str], *, src: Lang = "jp", tgt: Lang = "en"
    ) -> list[TranslationResult]:
        self.calls.append(list(texts))
        out: list[TranslationResult] = []
        for t in texts:
            if t in self.pending:
                out.append(TranslationResult(None, "pending", self.name))
            elif t in self.script and self.script[t] is None:
                out.append(TranslationResult(None, "failed", self.name))
            else:
                out.append(TranslationResult(self.script.get(t, t), "machine", self.name))
        return out


class TokenEngine:
    """A translator for protected texts: ``EN`` plus every placeholder of the input, in order.

    ``fail`` texts (masked lines, as the engine sees them) come back failed. Every call is
    recorded in ``calls``. Plain names and products go through unchanged in meaning: ``EN``.
    """

    name = "token"

    def __init__(self, fail: frozenset[str] = frozenset(), *, fail_all: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail
        self.fail_all = fail_all

    def translate(
        self, texts: Sequence[str], *, src: Lang = "jp", tgt: Lang = "en"
    ) -> list[TranslationResult]:
        self.calls.append(list(texts))
        return [
            TranslationResult(None, "failed", self.name)
            if self.fail_all or t in self.fail
            else TranslationResult(
                " ".join(["EN", *re.findall(r"<\w+/>", t)]), "machine", self.name
            )
            for t in texts
        ]
