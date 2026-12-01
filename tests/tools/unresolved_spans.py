"""List the bracket spans of the effect texts that the glossaries do not resolve.

Usage::

    uv run python tests/tools/unresolved_spans.py [--normalized DIR] [--glossary DIR]
        [--min-uses N] [--fandom data/review/fandom_names.json]

Counts uses over the distinct ``text_jp`` of ``data/normalized/batspi``. A span is
unresolved when ``GlossaryResolver.resolve`` and ``plan_span`` both give up on it.
``『』`` timings are checked separately. With ``--fandom`` a ready-to-paste
``keywords.csv`` draft is printed for the spans whose name is a fandom title.
"""

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

from bs_database.glossary import load_glossary
from bs_database.translate.protect import (
    GlossaryResolver,
    SpanKind,
    plan_span,
    protect,
    span_pattern,
)


def classify(kind: SpanKind, opener: str, inner: str) -> str:
    """Class of an unresolved span: unknown_head, guillemet, qualifier, other_kw or bare_kw."""
    if "：" in inner:
        return "unknown_head"
    if kind is SpanKind.GUILLEMET:
        return "guillemet"
    if kind is SpanKind.QUALIFIER:
        return "qualifier"
    if "/" in inner or "・" in inner or len(inner) > 12:
        return "other_kw"
    return "bare_kw"


def effect_texts(normalized: Path) -> set[str]:
    texts: set[str] = set()
    for path in sorted((normalized / "batspi").glob("*.json")):
        page = json.loads(path.read_text(encoding="utf-8")).get("page", {})
        for entry in page.get("entries", []):
            for effect in entry["text"]["effects"]:
                if effect.get("text_jp"):
                    texts.add(effect["text_jp"])
    return texts


def measure(
    texts: set[str], glossary_dir: Path
) -> tuple[dict[str, collections.Counter[tuple[str, str]]], int, collections.Counter[str]]:
    """Unresolved bracket spans by class, the bracket-span total and unresolved timings."""
    gl = load_glossary(glossary_dir)
    glyphs = [e.jp for e in gl.entries["symbols"] if len(e.jp) == 1]
    # timings.csv keys keep the 『』; the resolver receives the inner text
    timings = {e.jp.strip("『』"): e.en for e in gl.entries["timings"]}
    res = GlossaryResolver(gl, timings=timings, romanise=lambda s: "ROM")
    pattern = span_pattern(glyphs)
    by_class: dict[str, collections.Counter[tuple[str, str]]] = collections.defaultdict(
        collections.Counter
    )
    total = 0
    timing_unknown: collections.Counter[str] = collections.Counter()
    for text in texts:
        for span in protect(text, pattern)[1]:
            if span.kind is SpanKind.TIMING:
                if res.resolve(span.kind, span.inner) is None:
                    timing_unknown[span.text] += 1
                continue
            if span.kind not in (SpanKind.KEYWORD, SpanKind.GUILLEMET, SpanKind.QUALIFIER):
                continue
            total += 1
            if res.resolve(span.kind, span.inner) is not None or plan_span(span, res) is not None:
                continue
            key = (span.text[0], span.inner.partition("：")[0])
            by_class[classify(span.kind, span.text[0], span.inner)][key] += 1
    return by_class, total, timing_unknown


def fandom_titles(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {row["jp"]: row["title"] for row in data["keywords"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--normalized", type=Path, default=Path("data/normalized"))
    ap.add_argument("--glossary", type=Path, default=Path("data/glossary"))
    ap.add_argument("--min-uses", type=int, default=5)
    ap.add_argument("--fandom", type=Path, default=None)
    args = ap.parse_args(argv)

    texts = effect_texts(args.normalized)
    by_class, total, timing_unknown = measure(texts, args.glossary)
    uses = sum(sum(c.values()) for c in by_class.values())
    print(f"distinct texts {len(texts)}, bracket spans {total}, unresolved uses {uses}")
    print(f"unresolved timings {sum(timing_unknown.values())} ({len(timing_unknown)} distinct)")
    merged: collections.Counter[tuple[str, str]] = collections.Counter()
    for name, counter in by_class.items():
        print(f"{name}: distinct {len(counter)}, uses {sum(counter.values())}")
        merged.update(counter)
    print(f"\nkind | uses | bracket (uses >= {args.min_uses})")
    kind_of = {k: n for n, c in by_class.items() for k in c}
    shown = [(k, v) for k, v in merged.most_common() if v >= args.min_uses]
    for (opener, inner), n in shown:
        print(f"{kind_of[(opener, inner)]} | {n} | {opener}{inner}")
    print(f"rows >= {args.min_uses}: {len(shown)}, uses {sum(v for _, v in shown)} of {uses}")

    if args.fandom:
        titles = fandom_titles(args.fandom)
        writer = csv.writer(sys.stdout, lineterminator="\n")
        print("\njp,code,en,notes")
        for (_, inner), _n in shown:
            title = titles.get(inner)
            if title:
                writer.writerow([inner, "", title, f"fandom: {title}"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
