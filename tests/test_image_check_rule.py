"""Rule Q043: image URLs found dead by ``bsdb images check`` (#209)."""

import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from build_support import build, golden_documents
from golden_support import GLOSSARY_DIR, NORMALIZED_GOLDENS
from quality_support import clean_db
from typer.testing import CliRunner

from bs_database.build import BuildError
from bs_database.build.quality import load_image_check, rule, run_rules
from bs_database.cli import app

runner = CliRunner()


def _report(path: Path, results: list[tuple[str, str]]) -> Path:
    path.write_text(
        json.dumps(
            {
                "checked_at": "2026-12-07T10:00:00+00:00",
                "results": [{"url": u, "outcome": o} for u, o in results],
            }
        ),
        encoding="utf-8",
    )
    return path


def _urls(db: Path) -> list[str]:
    with sqlite3.connect(db) as conn:
        return [r[0] for r in conn.execute("SELECT source_url FROM printing_images ORDER BY id")]


def test_rule_is_a_warning_on_printing_images() -> None:
    q043 = rule("Q043")
    assert q043.severity.value == "warning"


def test_rule_is_quiet_without_a_report() -> None:
    conn = clean_db()
    assert not [f for f in run_rules(conn) if f.id == "Q043"]


def test_rule_lists_only_dead_urls_of_the_report() -> None:
    conn = clean_db()
    conn.execute(
        "INSERT INTO printing_images (id, printing_id, image_size_id, source_url)"
        " VALUES (2, 1, 1, 'https://example.test/2.png')"
    )
    conn.executemany(
        "INSERT INTO image_check VALUES (?, ?)",
        [
            ("https://example.test/1.png", "not_found"),
            ("https://example.test/2.png", "ok"),
            ("https://example.test/other.png", "error"),
        ],
    )
    rows = conn.execute(rule("Q043").sql).fetchall()
    assert rows == [("BS01-001 https://example.test/1.png", "printing_image", 1, 1)]


def test_build_reports_one_finding_and_the_report_used(tmp_path: Path) -> None:
    plain = tmp_path / "plain" / "x.db"
    build(plain, golden_documents())
    urls = _urls(plain)
    check = _report(tmp_path / "check.json", [(urls[0], "not_found"), (urls[1], "ok")])
    out = tmp_path / "x.db"
    result = build(out, golden_documents(), image_check=check)
    q043 = [f for f in result.findings if f.id == "Q043"]
    assert len(q043) == 1 and q043[0].count == 1
    with sqlite3.connect(out) as conn:
        assert (
            conn.execute(
                "SELECT entity_kind, example FROM findings WHERE rule_id = 'Q043'"
            ).fetchall()[0][0]
            == "printing_image"
        )
        assert conn.execute(
            "SELECT count(*) FROM sqlite_master WHERE name = 'image_check'"
        ).fetchone() == (0,)
    assert result.report_json is not None
    report = json.loads(result.report_json.read_text("utf-8"))
    assert report["image_check"] == {
        "path": str(check),
        "checked_at": "2026-12-07T10:00:00+00:00",
        "results": 2,
    }


def test_build_without_a_report_is_unchanged(tmp_path: Path) -> None:
    result = build(tmp_path / "x.db", golden_documents())
    assert not [f for f in result.findings if f.id == "Q043"]
    assert result.report_json is not None
    assert "image_check" not in json.loads(result.report_json.read_text("utf-8"))


def test_unreadable_report_fails_the_build(tmp_path: Path) -> None:
    bad = tmp_path / "check.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(BuildError, match="cannot read the image check report"):
        build(tmp_path / "x.db", golden_documents(), image_check=bad)
    with pytest.raises(BuildError):
        build(tmp_path / "y.db", golden_documents(), image_check=tmp_path / "missing.json")


def test_load_counts_results(tmp_path: Path) -> None:
    conn = sqlite3.connect(":memory:")
    info = load_image_check(conn, _report(tmp_path / "c.json", [("a", "ok"), ("b", "ok")]))
    assert info.results == 2


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv("BSDB_DATA_DIR", str(data))
    shutil.copytree(NORMALIZED_GOLDENS, data / "normalized" / "batspi")
    shutil.copytree(GLOSSARY_DIR, data / "glossary")
    return data


def test_cli_option_and_default_path(data_dir: Path, tmp_path: Path) -> None:
    assert runner.invoke(app, ["build"]).exit_code == 0
    db = data_dir / "battle_spirits.db"
    report = data_dir / "battle_spirits.build_report.json"
    assert "image_check" not in json.loads(report.read_text("utf-8"))
    url = _urls(db)[0]
    explicit = _report(tmp_path / "c.json", [(url, "not_image")])
    assert runner.invoke(app, ["build", "--image-check", str(explicit)]).exit_code == 0
    assert json.loads(report.read_text("utf-8"))["image_check"]["path"] == str(explicit)
    # default: <images_dir>/check.json when it exists
    (data_dir / "images").mkdir()
    _report(data_dir / "images" / "check.json", [(url, "not_found")])
    assert runner.invoke(app, ["build"]).exit_code == 0
    assert json.loads(report.read_text("utf-8"))["image_check"]["path"] == str(
        data_dir / "images" / "check.json"
    )
    assert "Q043" in runner.invoke(app, ["build"]).output
