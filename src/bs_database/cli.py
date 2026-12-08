"""Command-line interface for bs-database."""

import json
import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer

from bs_database import __version__
from bs_database.build import (
    BuildError,
    BuildQualityError,
    BuildResult,
    build_from_directories,
)
from bs_database.build.quality import Finding, Severity
from bs_database.deck import DeckError, NoDeckRules, SchemaTooOld, load_deck, validate_deck
from bs_database.glossary import GlossaryError, load_glossary
from bs_database.images import run_check, sample_urls, write_check_report
from bs_database.ingest.cache import CachedFetcher, RawCache
from bs_database.ingest.fandom import FandomApi
from bs_database.ingest.http import HttpClient
from bs_database.ingest.pipeline import RunOptions, run_pipeline
from bs_database.ingest.policy import StopRun
from bs_database.ingest.report import render
from bs_database.ingest.state import StateStore
from bs_database.log import configure_logging
from bs_database.normalize.pipeline import normalize_tree
from bs_database.normalize.protection import build_protection
from bs_database.normalize.report import (
    REPORT_MD,
    TEXT_FAILED_LIMIT,
    build_report,
    text_failures,
    write_report,
)
from bs_database.release import ReleaseError, make_release, verify_release
from bs_database.review.fandom import FANDOM_JSON, NameSource, fetch_names, write_names
from bs_database.review.render import REVIEW_MD, source_summary, write_review
from bs_database.review.run import run_review
from bs_database.review.source import ReviewError
from bs_database.settings import Settings
from bs_database.translate import Translator, make_translator, protected

app = typer.Typer(no_args_is_help=True, help="bsdb: Battle Spirits card database tooling.")


glossary_app = typer.Typer(no_args_is_help=True, help="Glossary curation tools.")
app.add_typer(glossary_app, name="glossary")

images_app = typer.Typer(no_args_is_help=True, help="Image link tools (no image is downloaded).")
app.add_typer(images_app, name="images")

release_app = typer.Typer(no_args_is_help=True, help="Build and verify the release assets.")
app.add_typer(release_app, name="release")

deck_app = typer.Typer(no_args_is_help=True, help="Deck file tools.")
app.add_typer(deck_app, name="deck")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"bsdb {__version__}")
        raise typer.Exit()


def _level_callback(value: str | None) -> str | None:
    if value is not None and not isinstance(logging.getLevelName(value.upper()), int):
        raise typer.BadParameter(f"unknown log level: {value}")
    return value


@app.callback()
def main(
    ctx: typer.Context,
    log_level: Annotated[
        str | None,
        typer.Option(
            "--log-level",
            callback=_level_callback,
            help="Root log level; overrides BSDB_LOG_LEVEL.",
        ),
    ] = None,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """bsdb: Battle Spirits card database tooling."""
    settings = Settings()
    ctx.obj = settings
    configure_logging(log_level or settings.log_level)


def _settings(ctx: typer.Context) -> Settings:
    settings: Settings = ctx.obj
    return settings


@app.command()
def normalize(
    ctx: typer.Context,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit 1 on any unmapped term (no glossary row) or when more than 2% of the "
            "distinct effect, flavor and condition texts failed to translate.",
        ),
    ] = False,
    max_chars: Annotated[
        int | None,
        typer.Option(
            "--max-chars",
            min=0,
            help="Send at most this many characters to the translation engine (0 = cache only).",
        ),
    ] = None,
) -> None:
    """Normalize data/parsed into data/normalized: glossary codes and English names.

    Card names, product names and families are machine-translated offline when the quickmt
    model is in BSDB_MT_MODEL_DIR and the mt group is installed; otherwise nothing is translated.
    Effect, flavor and condition texts follow in a second pass with glossary terms, symbols and
    card names protected from the engine; one --max-chars budget covers both passes.
    Writes _report.json and _report.md next to the pages.
    """
    settings = _settings(ctx)
    if not settings.parsed_dir.is_dir():
        typer.echo(f"error: parsed directory not found: {settings.parsed_dir}", err=True)
        raise typer.Exit(1)
    try:
        glossary = load_glossary(settings.glossary_dir)
    except GlossaryError as exc:
        typer.echo(f"error: invalid glossary in {settings.glossary_dir}:\n{exc}", err=True)
        raise typer.Exit(1) from exc
    translator = make_translator(settings, max_chars=max_chars)

    def text_translator(card_names: Mapping[str, str]) -> Translator:
        return protected(translator, build_protection(glossary, card_names))

    result = normalize_tree(
        settings.parsed_dir, settings.normalized_dir, glossary, translator, text_translator
    )
    report = build_report(result, translator.name, settings.parsed_dir)
    write_report(settings.normalized_dir, report)
    statuses = [r.status for r in result.translations.values()]
    typer.echo(
        f"Normalized {result.written} pages, {len(result.unmapped)} unmapped terms "
        f"({result.closed} closed), {len(report['uncurated'])} uncurated terms"
    )
    typer.echo(
        f"Translation ({translator.name}): {statuses.count('machine')} machine, "
        f"{statuses.count('pending')} pending, {statuses.count('failed')} failed"
    )
    texts = report["translation"]["texts"]
    failed_texts, distinct_texts = text_failures(result)
    typer.echo(
        f"Texts: {texts['machine']} machine, {texts['pending']} pending, "
        f"{failed_texts} failed of {distinct_texts} distinct"
    )
    typer.echo(f"Report: {settings.normalized_dir / REPORT_MD}")
    if result.failed:
        typer.echo(f"{len(result.failed)} pages failed", err=True)
        raise typer.Exit(1)
    if strict and any(not t.closed for t in result.unmapped):
        warnings = len(report["unmapped"]["warnings"])
        typer.echo(f"strict: {warnings} unmapped terms without a glossary row", err=True)
        raise typer.Exit(1)
    if strict and failed_texts > TEXT_FAILED_LIMIT * distinct_texts:
        typer.echo(
            f"strict: {failed_texts} of {distinct_texts} distinct texts failed to translate "
            f"(more than {TEXT_FAILED_LIMIT:.0%})",
            err=True,
        )
        raise typer.Exit(1)


@glossary_app.command("review")
def glossary_review(
    ctx: typer.Context,
    legacy_db: Annotated[
        Path,
        typer.Option("--legacy-db", help="The v0.1.0 battle_spirits.db snapshot (read-only)."),
    ],
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Output directory (default: <data dir>/review)."),
    ] = None,
    fandom: Annotated[
        Path | None,
        typer.Option("--fandom", help="fandom_names.json from `bsdb glossary fandom` (optional)."),
    ] = None,
) -> None:
    """Propose glossary rows from data/normalized and the legacy snapshot, for the owner.

    Writes review.md (families, keywords, timings, card classes, no_split candidates,
    product-code prefixes, untyped products, slug conflicts, legacy pairs) and ready-to-copy
    families.csv, keywords.csv, family_legacy_en.csv, timings.csv and card_classes.csv.
    Nothing under data/glossary is changed. Copy families.csv and family_legacy_en.csv
    together, and re-sort families.csv and keywords.csv by code after
    filling codes by hand (the loader requires it).
    """
    settings = _settings(ctx)
    try:
        load_glossary(settings.glossary_dir)
    except GlossaryError as exc:
        typer.echo(f"error: invalid glossary in {settings.glossary_dir}:\n{exc}", err=True)
        raise typer.Exit(1) from exc
    try:
        review = run_review(settings.normalized_dir, settings.glossary_dir, legacy_db, fandom)
    except ReviewError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    target = out or settings.data_dir / "review"
    write_review(target, review)
    typer.echo(
        f"Review: {len(review.families)} families, {len(review.keywords)} keywords, "
        f"{len(review.timings)} timings, {len(review.classes)} card classes, "
        f"{len(review.no_split)} no_split candidates, {len(review.prefixes)} prefixes, "
        f"{len(review.conflicts)} slug conflicts"
    )
    if review.with_fandom:
        typer.echo(f"Family names by source: {source_summary(review)}")
    typer.echo(f"Written to {target / REVIEW_MD} and the CSV files next to it")


def _build_fandom_api(settings: Settings) -> NameSource:
    """The one place the real fandom client is built (tests replace it with a fake)."""
    return FandomApi(settings)


@glossary_app.command("fandom")
def glossary_fandom(
    ctx: typer.Context,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Output directory (default: <data dir>/review)."),
    ] = None,
) -> None:
    """Fetch family, keyword and rarity names from the fandom wiki api (ADR 0009).

    Reads only api.php (about 20 requests, cached under the cache dir, 0 when cached) and writes
    fandom_names.json for ``bsdb glossary review --fandom``. A 403 or challenge page stops the
    run with exit 3. Nothing under data/glossary is changed.
    """
    settings = _settings(ctx)
    api = _build_fandom_api(settings)
    try:
        data = fetch_names(api)
    except StopRun as exc:
        typer.echo(f"stopped: {exc}", err=True)
        raise typer.Exit(3) from exc
    target = (out or settings.data_dir / "review") / FANDOM_JSON
    write_names(target, data)
    typer.echo(
        f"Fandom: {len(data.families)} families ({len(data.unmatched_families)} unmatched), "
        f"{len(data.keywords)} keywords ({len(data.unmatched_keywords)} unmatched), "
        f"{len(data.rarities)} rarities, {data.requests_made} requests"
    )
    typer.echo(f"Written to {target}")


def _render_findings(findings: Sequence[Finding]) -> list[str]:
    """The quality summary line and one line per finding (errors first)."""
    counts = {s: sum(1 for f in findings if f.severity is s) for s in Severity}
    lines = [
        f"Quality: {counts[Severity.ERROR]} errors, {counts[Severity.WARNING]} warnings, "
        f"{counts[Severity.INFO]} info"
    ]
    lines += [f"  [{f.severity}] {f.id}: {f.count}, {f.title}" for f in findings]
    return lines


def _render_build(result: BuildResult) -> str:
    """The build summary: rows per table, image association levels and quality findings."""
    lines = [
        f"Built {result.path}: {sum(result.table_counts.values())} rows in "
        f"{len(result.table_counts)} tables"
    ]
    lines += [f"  {name}: {count}" for name, count in result.table_counts.items()]
    if result.image_levels:
        levels = ", ".join(f"{k} {v}" for k, v in result.image_levels.items())
        lines.append(f"Image association levels: {levels}")
    lines += _render_findings(result.findings)
    if result.report_json is not None and result.report_md is not None:
        lines.append(f"Report: {result.report_json} and {result.report_md}")
    return "\n".join(lines)


@app.command()
def build(
    ctx: typer.Context,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Database file to write (default: BSDB_DB_PATH)."),
    ] = None,
    built_at: Annotated[
        str | None,
        typer.Option(
            "--built-at",
            help="Fixed ISO 8601 build time, so two builds of the same data are byte-identical.",
        ),
    ] = None,
    data_version: Annotated[
        str,
        typer.Option("--data-version", help="Release tag of the data (schema_meta), e.g. v0.5.0."),
    ] = "dev",
    strict: Annotated[
        bool,
        typer.Option("--strict", help="Fail the build on quality warnings too (not on info)."),
    ] = False,
    image_check: Annotated[
        Path | None,
        typer.Option(
            "--image-check",
            help="Image link check report whose dead URLs rule Q043 lists "
            "(default: <images dir>/check.json when it exists).",
        ),
    ] = None,
) -> None:
    """Build the SQLite database from data/normalized and the glossary (replaces the file).

    Reads the normalized card pages and the glossary, writes a fresh database in one
    transaction, runs the quality rules and replaces the output atomically. Quality errors
    (and warnings with --strict) fail the build and keep the old file. The report goes to
    <db-stem>.build_report.json and .md next to the database either way.
    """
    settings = _settings(ctx)
    if image_check is None and (settings.images_dir / "check.json").is_file():
        image_check = settings.images_dir / "check.json"
    if built_at is not None:
        try:
            datetime.fromisoformat(built_at)
        except ValueError as exc:
            raise typer.BadParameter(f"not an ISO 8601 time: {built_at!r}") from exc
    try:
        result = build_from_directories(
            out or settings.db_path,
            settings.normalized_dir,
            settings.glossary_dir,
            cache_dir=settings.cache_dir,
            built_at=built_at,
            data_version=data_version,
            strict=strict,
            image_check=image_check,
        )
    except GlossaryError as exc:
        typer.echo(f"error: invalid glossary in {settings.glossary_dir}:\n{exc}", err=True)
        raise typer.Exit(1) from exc
    except BuildQualityError as exc:
        typer.echo(f"error: {exc}", err=True)
        typer.echo("\n".join(_render_findings(exc.findings)), err=True)
        typer.echo(f"Report: {exc.report_json} and {exc.report_md}", err=True)
        raise typer.Exit(1) from exc
    except BuildError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(_render_build(result))


_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_DURATION = re.compile(r"(\d+)([smhdw])")


def parse_duration(text: str) -> timedelta:
    """``<int><unit>`` with units ``s m h d w`` (``30d``, ``12h``)."""
    match = _DURATION.fullmatch(text.strip().lower())
    if match is None:
        raise typer.BadParameter(f"expected <int><unit> with unit s, m, h, d or w, got {text!r}")
    return timedelta(seconds=int(match[1]) * _UNITS[match[2]])


def _build_http_client(settings: Settings) -> HttpClient:
    """The one place the real network client is built (tests replace it with a fake)."""
    return HttpClient(settings)


@app.command()
def scrape(
    ctx: typer.Context,
    sets: Annotated[
        list[str] | None,
        typer.Option(
            "--set",
            help="Only sets whose Japanese product name contains this text (repeatable).",
        ),
    ] = None,
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Fetch again every page this run visits.")
    ] = False,
    max_age: Annotated[
        str | None,
        typer.Option("--max-age", help="Fetch again cached pages older than this (30d, 12h)."),
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help="Take at most this many card pages.")
    ] = None,
    retry_failed: Annotated[
        bool,
        typer.Option(
            "--retry-failed",
            help="Give new attempts to pages that failed with a parse error (after a parser fix).",
        ),
    ] = False,
    offline: Annotated[
        bool,
        typer.Option(
            "--offline",
            help="Use the cache only: a page not in it is skipped, no request is ever made.",
        ),
    ] = False,
    reparse: Annotated[
        bool,
        typer.Option(
            "--reparse",
            help="Parse every parsed card page again from the cache (after a schema change). "
            "Combine with --offline to make no request.",
        ),
    ] = False,
) -> None:
    """Scrape card pages from batspi.com into data/parsed, resuming where the last run stopped."""
    settings = _settings(ctx)
    age = parse_duration(max_age) if max_age is not None else None
    client = _build_http_client(settings)
    fetcher = CachedFetcher(
        client, RawCache(settings.cache_dir), refresh=refresh, max_age=age, offline=offline
    )
    options = RunOptions(
        sets=tuple(sets or ()), limit=limit, retry_failed=retry_failed, reparse=reparse
    )
    with StateStore(settings.state_db_path) as store:
        report = run_pipeline(
            settings, fetcher, store, requests_made=lambda: client.requests_made, options=options
        )
    typer.echo(render(report))
    if report.exit_code:
        raise typer.Exit(report.exit_code)


@images_app.command("check")
def images_check(
    ctx: typer.Context,
    db: Annotated[
        Path | None, typer.Option("--db", help="Built database (default: BSDB_DB_PATH).")
    ] = None,
    sample: Annotated[int, typer.Option("--sample", min=1, help="URLs to check.")] = 300,
    size: Annotated[str, typer.Option("--size", help="Image size: large, small or all.")] = "large",
    prefix: Annotated[
        str | None, typer.Option("--prefix", help="Only this card/<dir> (BS01, SD, 26R...).")
    ] = None,
    seed: Annotated[int, typer.Option("--seed", help="Sampling seed.")] = 0,
    out: Annotated[
        Path | None, typer.Option("--out", help="Report path (default: data/images/check.json).")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print the sample and time estimate, send nothing.")
    ] = False,
) -> None:
    """Send HEAD requests to a stratified sample of image URLs; no image bytes are kept.

    Writes check.json (also when the run stops early; the exit code is then 1).
    """
    settings = _settings(ctx)
    if size not in ("large", "small", "all"):
        raise typer.BadParameter("must be large, small or all", param_hint="--size")
    db_path = db or settings.db_path
    if not db_path.is_file():
        typer.echo(f"error: database not found: {db_path}", err=True)
        raise typer.Exit(1)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        items = sample_urls(conn, n=sample, size=size, prefix=prefix, seed=seed)
    finally:
        conn.close()
    if not items:
        typer.echo("error: no image URLs match", err=True)
        raise typer.Exit(1)
    per_dir = Counter(item.dir for item in items)
    if dry_run:
        for name, count in sorted(per_dir.items()):
            typer.echo(f"{name:<6} {count:>5}")
        delay = max(settings.request_delay, 10.0)
        typer.echo(
            f"{len(items)} URLs, about {len(items) * delay / 60:.0f} min at {delay:g} s "
            "(robots.txt Crawl-delay not read yet); nothing sent"
        )
        return
    client = _build_http_client(settings)
    report = run_check(client, items, db=str(db_path), size=size)
    target = out or settings.images_dir / "check.json"
    write_check_report(report, target)
    typer.echo(
        f"{'dir':<6} {'checked':>7} {'ok':>5} {'not_found':>9} {'not_image':>9} {'error':>5}"
    )
    for name, c in report["summary"].items():
        typer.echo(
            f"{name:<6} {c['checked']:>7} {c['ok']:>5} {c['not_found']:>9} "
            f"{c['not_image']:>9} {c['error']:>5}"
        )
    typer.echo(f"Wrote {target}")
    if "stopped" in report:
        typer.echo(f"stopped: {report['stopped']}", err=True)
        raise typer.Exit(1)


@release_app.command("make")
def release_make(
    ctx: typer.Context,
    tag: Annotated[str, typer.Argument(help="Release tag, vX.Y.Z.")],
    out: Annotated[Path, typer.Option("--out", help="Directory for the release assets.")] = Path(
        "dist/release"
    ),
    built_at: Annotated[
        str | None,
        typer.Option("--built-at", help="Fixed ISO 8601 build time (identical checksums)."),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Replace a database already in --out.")
    ] = False,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Also fail on quality warnings (errors always fail the release).",
        ),
    ] = False,
) -> None:
    """Build the database for TAG, check its stamps and write SHA256SUMS and notes."""
    settings = _settings(ctx)
    if built_at is not None:
        try:
            datetime.fromisoformat(built_at)
        except ValueError as exc:
            raise typer.BadParameter(f"not an ISO 8601 time: {built_at!r}") from exc
    try:
        result = make_release(
            tag,
            out,
            settings.normalized_dir,
            settings.glossary_dir,
            cache_dir=settings.cache_dir,
            built_at=built_at,
            force=force,
            strict=strict,
        )
    except ValueError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from exc
    except GlossaryError as exc:
        typer.echo(f"error: invalid glossary in {settings.glossary_dir}:\n{exc}", err=True)
        raise typer.Exit(1) from exc
    except BuildQualityError as exc:
        typer.echo(f"error: {exc}", err=True)
        typer.echo("\n".join(_render_findings(exc.findings)), err=True)
        raise typer.Exit(1) from exc
    except (BuildError, ReleaseError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Release {tag} written to {result.out} "
        f"(schema {result.meta['schema_version']}); {result.sums.name}, {result.notes.name}"
    )


@release_app.command("verify")
def release_verify(
    directory: Annotated[Path, typer.Argument(help="Directory with the downloaded assets.")],
    tag: Annotated[
        str | None, typer.Option("--tag", help="Release tag the data_version must equal.")
    ] = None,
) -> None:
    """Re-check the checksums, version stamps and notices of release assets."""
    try:
        meta = verify_release(directory, tag)
    except ReleaseError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"OK: schema {meta['schema_version']}, data {meta['data_version']}, "
        f"built {meta['built_at']}"
    )


@deck_app.command("validate")
def deck_validate(
    ctx: typer.Context,
    file: Annotated[Path, typer.Argument(help="Deck file (TOML: format and [cards]).")],
    db: Annotated[
        Path | None, typer.Option("--db", help="Built database (default: BSDB_DB_PATH).")
    ] = None,
    json_out: Annotated[
        Path | None, typer.Option("--json", help="Also write the report as JSON to this path.")
    ] = None,
) -> None:
    """Check a deck against the format rules, bans and copy limits in the database.

    Exit 0 if legal, 1 if it breaks a rule, 2 if the deck file or database cannot be used.
    """
    settings = _settings(ctx)
    try:
        deck = load_deck(file)
    except DeckError as exc:
        typer.echo(f"error: {file}: {exc}", err=True)
        raise typer.Exit(2) from exc
    db_path = db or settings.db_path
    if not db_path.is_file():
        typer.echo(f"error: database not found: {db_path}", err=True)
        raise typer.Exit(2)
    try:
        conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            result = validate_deck(conn, deck)
        finally:
            conn.close()
    except (SchemaTooOld, NoDeckRules) as exc:
        typer.echo(f"error: {db_path}: {exc}", err=True)
        raise typer.Exit(2) from exc
    except sqlite3.DatabaseError as exc:
        typer.echo(f"error: {db_path}: not a usable database ({exc})", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Deck {file}: format {result.format}, {result.total} cards")
    if result.legal:
        typer.echo("OK: the deck is legal")
    else:
        typer.echo(f"{len(result.violations)} violation(s):")
        for v in result.violations:
            typer.echo(f"- [{v.code}] {v.message}")
    if json_out is not None:
        payload = {
            "deck": str(file),
            "format": result.format,
            "total": result.total,
            "legal": result.legal,
            "violations": [
                {"code": v.code, "message": v.message, "numbers": v.numbers}
                for v in result.violations
            ],
        }
        try:
            json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
        except OSError as exc:
            typer.echo(f"error: cannot write {json_out}: {exc.strerror or exc}", err=True)
            raise typer.Exit(2) from exc
    if not result.legal:
        raise typer.Exit(1)
