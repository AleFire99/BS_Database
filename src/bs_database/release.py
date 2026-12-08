"""Package and verify the release assets (#216, ADR 0016).

``make_release`` builds the database for a tag, checks that the version stamps agree and writes
``SHA256SUMS`` and ``release-notes-extra.md``. ``verify_release`` re-checks a directory of
downloaded assets; it needs only the files and the packaged ``schema.sql``.
"""

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from bs_database.build import build_from_directories
from bs_database.build.builder import schema_version_text
from bs_database.notices import render_markdown
from bs_database.schema import load_schema_sql

DB_NAME = "battle_spirits.db"
REPORT_NAMES = ("battle_spirits.build_report.json", "battle_spirits.build_report.md")
SUMS_NAME = "SHA256SUMS"
NOTES_NAME = "release-notes-extra.md"
TAG_PATTERN = re.compile(r"v\d+\.\d+\.\d+")
REQUIRED_NOTICES = ("attribution", "credit")
COUNTED_TABLES = ("cards", "card_numbers", "printings", "products", "card_effects")


class ReleaseError(Exception):
    """A release check failed; the message says what."""


def validate_tag(tag: str) -> None:
    if not TAG_PATTERN.fullmatch(tag):
        raise ValueError(f"tag must look like vX.Y.Z, got {tag!r}")


def schema_user_version() -> int:
    match = re.search(r"^PRAGMA user_version = (\d+);", load_schema_sql(), re.MULTILINE)
    if match is None:
        raise ReleaseError("schema.sql has no PRAGMA user_version")
    return int(match[1])


def check_database(db: Path, tag: str | None) -> dict[str, str]:
    """Check stamps and notices of ``db``; return its ``schema_meta`` row as a dict."""
    expected = schema_user_version()
    problems: list[str] = []
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        (user_version,) = conn.execute("PRAGMA user_version").fetchone()
        row = conn.execute(
            "SELECT schema_version, data_version, built_at FROM schema_meta"
        ).fetchone()
        kinds = {k for (k,) in conn.execute("SELECT kind FROM notices WHERE trim(text) != ''")}
    if user_version != expected:
        problems.append(f"PRAGMA user_version is {user_version}, schema.sql has {expected}")
    if row is None:
        raise ReleaseError("schema_meta is empty")
    schema_version, data_version, built_at = row
    if schema_version != schema_version_text(expected):
        problems.append(
            f"schema_meta.schema_version is {schema_version!r}, "
            f"expected {schema_version_text(expected)!r}"
        )
    if tag is not None and data_version != tag:
        problems.append(f"schema_meta.data_version is {data_version!r}, expected {tag!r}")
    for kind in REQUIRED_NOTICES:
        if kind not in kinds:
            problems.append(f"notices has no {kind} row")
    if problems:
        raise ReleaseError("; ".join(problems))
    return {"schema_version": schema_version, "data_version": data_version, "built_at": built_at}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_sums(out: Path) -> Path:
    names = sorted((DB_NAME, *REPORT_NAMES))
    text = "".join(f"{_sha256(out / name)}  {name}\n" for name in names)
    path = out / SUMS_NAME
    path.write_text(text, encoding="utf-8")
    return path


def _notes(db: Path, meta: dict[str, str]) -> str:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        counts = {
            t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in COUNTED_TABLES
        }
    rows = "\n".join(f"| {t} | {n} |" for t, n in counts.items())
    return (
        "## Database\n\n"
        f"- Schema version: {meta['schema_version']}\n"
        f"- Data version: {meta['data_version']}\n"
        f"- Built at: {meta['built_at']}\n\n"
        f"| Table | Rows |\n| --- | ---: |\n{rows}\n\n"
        "## Verify\n\n"
        "```bash\n"
        f"sha256sum -c {SUMS_NAME}\n"
        f"sqlite3 {DB_NAME} 'PRAGMA user_version'\n"
        "```\n\n"
        "## Attribution and credits\n\n" + render_markdown()
    )


@dataclass(frozen=True)
class ReleaseResult:
    out: Path
    meta: dict[str, str]
    sums: Path
    notes: Path


def make_release(
    tag: str,
    out: Path,
    normalized_dir: Path,
    glossary_dir: Path,
    *,
    cache_dir: Path | None = None,
    built_at: str | None = None,
    force: bool = False,
    strict: bool = False,
) -> ReleaseResult:
    validate_tag(tag)
    db = out / DB_NAME
    if db.exists() and not force:
        raise ReleaseError(f"{db} already exists; use --force to replace it")
    out.mkdir(parents=True, exist_ok=True)
    build_from_directories(
        db,
        normalized_dir,
        glossary_dir,
        cache_dir=cache_dir,
        built_at=built_at,
        data_version=tag,
        strict=strict,
    )
    meta = check_database(db, tag)
    sums = write_sums(out)
    notes = out / NOTES_NAME
    notes.write_text(_notes(db, meta), encoding="utf-8")
    return ReleaseResult(out, meta, sums, notes)


def verify_release(directory: Path, tag: str | None = None) -> dict[str, str]:
    """Re-hash every file in SHA256SUMS and re-run the DB checks; raise on any failure."""
    sums = directory / SUMS_NAME
    if not sums.is_file():
        raise ReleaseError(f"{sums} not found")
    problems: list[str] = []
    listed: set[str] = set()
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, name = line.partition("  ")
        listed.add(name)
        path = directory / name
        if not path.is_file():
            problems.append(f"{name}: missing")
        elif _sha256(path) != digest:
            problems.append(f"{name}: checksum mismatch")
    if DB_NAME not in listed:
        problems.append(f"{DB_NAME} is not listed in {SUMS_NAME}")
    if problems:
        raise ReleaseError("; ".join(problems))
    return check_database(directory / DB_NAME, tag)
