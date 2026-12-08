"""``bsdb release make`` and ``verify`` on the normalized goldens (#216)."""

import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from bs_database.cli import app

GOLDENS = Path(__file__).parent / "goldens" / "normalized"
BUILT_AT = "2026-01-01T00:00:00Z"
runner = CliRunner()


@pytest.fixture(autouse=True)
def _fixture_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BSDB_NORMALIZED_DIR", str(GOLDENS))


def _make(out: Path, *extra: str, tag: str = "v0.0.0") -> Any:
    return runner.invoke(
        app,
        ["release", "make", tag, "--no-strict", "--out", str(out), "--built-at", BUILT_AT, *extra],
    )


@pytest.fixture(scope="module")
def release(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("rel")
    monkey = pytest.MonkeyPatch()
    monkey.setenv("BSDB_NORMALIZED_DIR", str(GOLDENS))
    try:
        result = _make(out)
    finally:
        monkey.undo()
    assert result.exit_code == 0, result.output
    return out


def _copy(release: Path, tmp_path: Path) -> Path:
    dest = tmp_path / "copy"
    shutil.copytree(release, dest)
    return dest


def test_happy_path(release: Path) -> None:
    assert sorted(p.name for p in release.iterdir()) == [
        "SHA256SUMS",
        "battle_spirits.build_report.json",
        "battle_spirits.build_report.md",
        "battle_spirits.db",
        "release-notes-extra.md",
    ]
    names = [ln.split("  ")[1] for ln in (release / "SHA256SUMS").read_text().splitlines()]
    assert names == sorted(names)
    assert "release-notes-extra.md" not in names
    notes = (release / "release-notes-extra.md").read_text()
    for part in ("## Database", "sha256sum -c SHA256SUMS", "PRAGMA user_version", "batspi.com"):
        assert part in notes
    result = runner.invoke(app, ["release", "verify", str(release), "--tag", "v0.0.0"])
    assert result.exit_code == 0, result.output


def test_bad_tag_format(tmp_path: Path) -> None:
    result = _make(tmp_path / "o", tag="0.1")
    assert result.exit_code == 2
    assert not (tmp_path / "o" / "battle_spirits.db").exists()


def test_verify_tag_mismatch(release: Path) -> None:
    result = runner.invoke(app, ["release", "verify", str(release), "--tag", "v9.9.9"])
    assert result.exit_code == 1
    assert "data_version" in result.output


def test_tampered_file(release: Path, tmp_path: Path) -> None:
    copy = _copy(release, tmp_path)
    with (copy / "battle_spirits.build_report.md").open("a") as handle:
        handle.write("tampered\n")
    result = runner.invoke(app, ["release", "verify", str(copy)])
    assert result.exit_code == 1
    assert "build_report.md: checksum mismatch" in result.output


def test_missing_file(release: Path, tmp_path: Path) -> None:
    copy = _copy(release, tmp_path)
    (copy / "battle_spirits.build_report.json").unlink()
    result = runner.invoke(app, ["release", "verify", str(copy)])
    assert result.exit_code == 1
    assert "build_report.json: missing" in result.output


def test_missing_notices_fail_verify(release: Path, tmp_path: Path) -> None:
    from bs_database.release import write_sums

    copy = _copy(release, tmp_path)
    with sqlite3.connect(copy / "battle_spirits.db") as conn:
        conn.execute("DELETE FROM notices WHERE kind = 'credit'")
    write_sums(copy)
    result = runner.invoke(app, ["release", "verify", str(copy)])
    assert result.exit_code == 1
    assert "no credit row" in result.output


def test_deterministic_rebuild(release: Path, tmp_path: Path) -> None:
    result = _make(tmp_path / "again")
    assert result.exit_code == 0
    assert (tmp_path / "again" / "SHA256SUMS").read_bytes() == (release / "SHA256SUMS").read_bytes()


def test_refuses_existing_output_without_force(tmp_path: Path) -> None:
    out = tmp_path / "o"
    out.mkdir()
    (out / "battle_spirits.db").write_bytes(b"keep")
    result = _make(out)
    assert result.exit_code == 1
    assert (out / "battle_spirits.db").read_bytes() == b"keep"
    assert _make(out, "--force").exit_code == 0
