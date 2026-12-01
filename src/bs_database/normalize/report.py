"""The normalize report (#95, ADR 0008): unmapped terms and translation coverage.

``_report.json`` and ``_report.md`` sit at the root of the normalized directory, outside the
``*/*.json`` page glob. They are deterministic: no timestamps, everything sorted. Engine call
statistics (cache hits, characters sent) depend on the cache state, so they go to the log and
stdout, not here.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bs_database.glossary import CLOSED
from bs_database.ingest.atomic import atomic_write
from bs_database.normalize.pipeline import TreeResult

REPORT_SCHEMA_VERSION = "1.3.0"
REPORT_JSON = "_report.json"
REPORT_MD = "_report.md"
SAMPLE_URLS = 5
TOP_RESIDUES = 10
CATEGORIES = ("families", "names", "products")
TEXT_CATEGORIES = ("effects", "flavors", "conditions")
TEXT_FAILED_LIMIT = 0.02  # --strict fails above this share of failed distinct texts (ADR 0012)


def text_coverage(result: TreeResult) -> dict[str, Any]:
    """Coverage of the effect, flavor and condition texts, per field and over their union.

    Counts are of distinct Japanese strings. ``texts`` is the union (a string used in two fields
    counts once), the same denominator as the ``--strict`` check.
    """
    out: dict[str, Any] = {}

    def status(text: str) -> str:
        found = result.text_translations.get(text)  # no result without a text translator
        return found.status if found else "pending"

    union_texts = set(result.text_translations)
    for category in TEXT_CATEGORIES:
        requested = getattr(result.text_requests, category)
        union_texts.update(requested)
        statuses = [status(t) for t in requested]
        out[category] = {
            "distinct": len(requested),
            "from_glossary_or_batspi": 0,
            "chars_to_translate": sum(len(t) for t in requested),
            "machine": statuses.count("machine"),
            "pending": statuses.count("pending"),
            "failed": statuses.count("failed"),
        }
    union = [status(t) for t in sorted(union_texts)]
    out["texts"] = {
        "distinct": len(union),
        "machine": union.count("machine"),
        "pending": union.count("pending"),
        "failed": union.count("failed"),
        "failed_share": round(union.count("failed") / len(union), 4) if union else 0.0,
        "limit": TEXT_FAILED_LIMIT,
    }
    return out


def text_failures(result: TreeResult) -> tuple[int, int]:
    """``(failed, distinct)`` over the effect, flavor and condition texts of the run."""
    texts = text_coverage(result)["texts"]
    return texts["failed"], texts["distinct"]


def _terms(pages: Mapping[tuple[str, str], frozenset[str]], *, closed: bool | None) -> list[Any]:
    out: list[dict[str, Any]] = []
    for (kind, jp), urls in sorted(pages.items()):
        if closed is not None and (kind in CLOSED) is not closed:
            continue
        out.append(
            {"kind": kind, "jp": jp, "pages": len(urls), "samples": sorted(urls)[:SAMPLE_URLS]}
        )
    return out


def _coverage(result: TreeResult, category: str) -> dict[str, int]:
    distinct = getattr(result.texts, category)
    requested = getattr(result.requests, category)
    statuses = [result.translations[t].status for t in requested]
    return {
        "distinct": len(distinct),
        "from_glossary_or_batspi": len(distinct) - len(requested),
        "chars_to_translate": sum(len(t) for t in requested),
        "machine": statuses.count("machine"),
        "pending": statuses.count("pending"),
        "failed": statuses.count("failed"),
    }


def _headers(result: TreeResult) -> dict[str, Any]:
    ranked = sorted(result.header_residues.items(), key=lambda item: (-item[1], item[0]))
    return {
        "composed": result.headers_composed,
        "uncomposed": sum(result.header_residues.values()),
        "residues": [{"residue": r, "effects": n} for r, n in ranked[:TOP_RESIDUES]],
    }


def build_report(result: TreeResult, engine: str, parsed_dir: Path) -> dict[str, Any]:
    """The report as JSON-ready data. Failed pages are listed relative to ``parsed_dir``."""
    failed = sorted(p.relative_to(parsed_dir).as_posix() for p in result.failed)
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "engine": engine,
        "pages": {"written": result.written, "failed": failed},
        "unmapped": {
            "closed": _terms(result.unmapped_pages, closed=True),
            "warnings": _terms(result.unmapped_pages, closed=False),
        },
        "uncurated": _terms(result.uncurated_pages, closed=None),
        "headers": _headers(result),
        "translation": {c: _coverage(result, c) for c in CATEGORIES} | text_coverage(result),
    }


def render_json(report: Mapping[str, Any]) -> str:
    """Stable JSON text of ``report``."""
    return json.dumps(report, ensure_ascii=False, indent=2) + "\n"


def _cell(text: object) -> str:
    """Make ``text`` safe inside a Markdown table cell."""
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _term_lines(title: str, terms: list[dict[str, Any]]) -> list[str]:
    lines = [f"## {title} ({len(terms)})", ""]
    if not terms:
        return [*lines, "None.", ""]
    lines += ["| Kind | Japanese | Pages | Sample |", "| --- | --- | ---: | --- |"]
    for t in terms:
        sample = t["samples"][0] if t["samples"] else ""
        lines.append(f"| {_cell(t['kind'])} | {_cell(t['jp'])} | {t['pages']} | {_cell(sample)} |")
    return [*lines, ""]


def _row(label: str, c: Mapping[str, Any], glossary: object, chars: object) -> str:
    share = f"{100 * c['failed'] / c['distinct']:.1f}%" if c["distinct"] else "0.0%"
    return (
        f"| {label} | {c['distinct']} | {glossary} | {chars} | {c['machine']} | {c['pending']} "
        f"| {c['failed']} | {share} |"
    )


def render_markdown(report: Mapping[str, Any]) -> str:
    """A human-readable version of ``report``."""
    pages = report["pages"]
    lines = [
        "# Normalize report",
        "",
        f"Engine: `{report['engine']}`. Pages written: {pages['written']}, "
        f"failed: {len(pages['failed'])}.",
        "",
    ]
    if pages["failed"]:
        lines += ["## Failed pages", "", *[f"- `{p}`" for p in pages["failed"]], ""]
    lines += _term_lines("Unmapped, closed (errors)", report["unmapped"]["closed"])
    lines += _term_lines("Unmapped, warnings (strict fails)", report["unmapped"]["warnings"])
    lines += _term_lines("Uncurated (glossary row without a code)", report["uncurated"])
    headers = report["headers"]
    lines += [
        "## Headers",
        "",
        f"Composed: {headers['composed']}. Not composed: {headers['uncomposed']} (`header_en` "
        "stays empty; not an error).",
        "",
    ]
    if headers["residues"]:
        lines += ["| Residue | Effects |", "| --- | ---: |"]
        lines += [f"| {_cell(r['residue'])} | {r['effects']} |" for r in headers["residues"]]
        lines.append("")
    lines += [
        "## Translation",
        "",
        "| Category | Distinct | Glossary or batspi | To translate (chars) | Machine | Pending "
        "| Failed | Failed % |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for category in (*CATEGORIES, *TEXT_CATEGORIES):
        c = report["translation"][category]
        lines.append(_row(category, c, c["from_glossary_or_batspi"], c["chars_to_translate"]))
    t = report["translation"]["texts"]
    lines.append(_row("total texts", t, "", ""))
    return "\n".join([*lines, ""])


def write_report(normalized_dir: Path, report: Mapping[str, Any]) -> None:
    """Write ``_report.json`` and ``_report.md`` atomically into ``normalized_dir``."""
    normalized_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(normalized_dir / REPORT_JSON, render_json(report).encode("utf-8"))
    atomic_write(normalized_dir / REPORT_MD, render_markdown(report).encode("utf-8"))
