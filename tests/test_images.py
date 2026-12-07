"""Sampler and runner of the image link check (#208)."""

import json
import sqlite3
from collections import Counter
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bs_database import cli
from bs_database.cli import app
from bs_database.images import outcome, run_check, sample_urls, url_dir, write_check_report
from bs_database.images.sample import SampleItem
from bs_database.ingest.http import Blocked, Checked, Skipped
from bs_database.schema import load_schema_sql

runner = CliRunner()
SIZES = {"BS1": 40, "BS2": 20, "SD": 3}  # dir -> number of printings


def make_db(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path) if path else ":memory:")
    conn.executescript(load_schema_sql())
    conn.execute("PRAGMA foreign_keys = OFF")
    row = 0
    for d, count in SIZES.items():
        for i in range(count):
            for size_id, middle in ((1, "small/"), (2, "")):
                row += 1
                conn.execute(
                    "INSERT INTO printing_images (id, printing_id, image_size_id, source_url) "
                    "VALUES (?, ?, ?, ?)",
                    (row, row, size_id, f"https://batspi.com/card/{d}/{middle}{d}-{i:03d}.jpg"),
                )
    conn.commit()
    return conn


def test_url_dir() -> None:
    assert url_dir("https://batspi.com/card/BS1/small/x.jpg") == "BS1"
    assert url_dir("https://batspi.com/other.jpg") == "?"


def test_stratified_sample() -> None:
    items = sample_urls(make_db(), n=20)
    per_dir = Counter(i.dir for i in items)
    assert per_dir["SD"] == 3  # fewer than 5 available: all of them
    assert per_dir["BS2"] >= 5
    assert per_dir["BS1"] > per_dir["BS2"]  # proportional to the dir size
    assert len(items) == 20
    assert {i.size for i in items} == {"large"}
    assert [i.url for i in items] == sorted(i.url for i in items)
    assert len({i.url for i in items}) == len(items)


def test_minimum_per_dir_beats_a_tiny_sample() -> None:
    per_dir = Counter(i.dir for i in sample_urls(make_db(), n=1))
    assert per_dir == {"BS1": 5, "BS2": 5, "SD": 3}


def test_deterministic_and_seeded() -> None:
    conn = make_db()
    assert sample_urls(conn, n=15, seed=1) == sample_urls(conn, n=15, seed=1)
    assert sample_urls(conn, n=15, seed=1) != sample_urls(conn, n=15, seed=2)


def test_prefix_and_size_filters() -> None:
    conn = make_db()
    items = sample_urls(conn, n=10, size="small", prefix="BS2")
    assert {i.dir for i in items} == {"BS2"}
    assert all("/small/" in i.url and i.size == "small" for i in items)
    both = sample_urls(conn, n=1000, size="all")
    assert len(both) == 2 * sum(SIZES.values())
    assert sample_urls(conn, prefix="nope") == []


def test_outcome() -> None:
    assert outcome(Checked("u", 200, "image/jpeg", 1)) == "ok"
    assert outcome(Checked("u", 206, "image/png", 1)) == "ok"
    assert outcome(Checked("u", 404, None, None)) == "not_found"
    assert outcome(Checked("u", 410, None, None)) == "not_found"
    assert outcome(Checked("u", 200, "text/html", None)) == "not_image"
    assert outcome(Checked("u", 200, None, None)) == "not_image"
    assert outcome(Checked("u", 500, None, None)) == "error"
    assert outcome(Skipped("u", "disallowed")) == "error"


class FakeChecker:
    """Answers per URL; a ``Blocked`` entry raises."""

    def __init__(self, answers: dict[str, Checked | Skipped | Blocked], delay: float = 12.0):
        self.answers = answers
        self.request_delay = delay
        self.seen: list[str] = []

    def check(self, url: str) -> Checked | Skipped:
        self.seen.append(url)
        answer = self.answers.get(url, Checked(url, 200, "image/jpeg", 10))
        if isinstance(answer, Blocked):
            raise answer
        return answer


ITEMS = [
    SampleItem(f"https://batspi.com/card/{d}/{n}.jpg", d, "large")
    for d, n in [("A", "1"), ("A", "2"), ("B", "3"), ("B", "4")]
]


def test_run_check_report_and_atomic_write(tmp_path: Path) -> None:
    checker = FakeChecker({ITEMS[1].url: Checked(ITEMS[1].url, 404, None, None)})
    report = run_check(checker, ITEMS, db="x.db", size="large")
    assert "stopped" not in report
    assert report["sample"] == 4 and report["delay_s"] == 12.0
    assert report["summary"]["A"] == {
        "checked": 2,
        "ok": 1,
        "not_found": 1,
        "not_image": 0,
        "error": 0,
    }
    assert report["results"][0] == {
        "url": ITEMS[0].url,
        "dir": "A",
        "size": "large",
        "status": 200,
        "content_type": "image/jpeg",
        "content_length": 10,
        "outcome": "ok",
    }
    out = tmp_path / "sub" / "check.json"
    write_check_report(report, out)
    assert json.loads(out.read_text(encoding="utf-8")) == report
    assert not list(out.parent.glob("*.tmp"))


def test_stop_run_gives_partial_report() -> None:
    checker = FakeChecker({ITEMS[2].url: Blocked("403")})
    report = run_check(checker, ITEMS, db="x.db", size="large")
    assert report["stopped"].startswith("Blocked")
    assert len(report["results"]) == 2
    assert checker.seen == [i.url for i in ITEMS[:3]]


@pytest.fixture
def db_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BSDB_DATA_DIR", str(tmp_path / "data"))
    path = tmp_path / "t.db"
    make_db(path).close()
    return path


def test_cli_dry_run_sends_nothing(db_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_client(settings: object) -> None:
        raise AssertionError("dry run must not build a client")

    monkeypatch.setattr(cli, "_build_http_client", no_client)
    result = runner.invoke(
        app, ["images", "check", "--db", str(db_file), "--sample", "20", "--dry-run"]
    )
    assert result.exit_code == 0, result.output
    assert "20 URLs" in result.output and "BS1" in result.output and "nothing sent" in result.output


def test_cli_run_writes_report(
    db_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = FakeChecker({})
    monkeypatch.setattr(cli, "_build_http_client", lambda settings: checker)
    out = tmp_path / "out" / "check.json"
    result = runner.invoke(
        app, ["images", "check", "--db", str(db_file), "--sample", "20", "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["sample"] == 20 and len(report["results"]) == 20
    assert "BS1" in result.output and "checked" in result.output


def test_cli_stopped_run_exits_nonzero(
    db_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = sample_urls(sqlite3.connect(db_file), n=20)[0].url
    checker = FakeChecker({first: Blocked("403")})
    monkeypatch.setattr(cli, "_build_http_client", lambda settings: checker)
    out = tmp_path / "check.json"
    result = runner.invoke(
        app, ["images", "check", "--db", str(db_file), "--sample", "20", "--out", str(out)]
    )
    assert result.exit_code == 1
    assert json.loads(out.read_text(encoding="utf-8"))["stopped"].startswith("Blocked")


def test_cli_rejects_bad_size_and_missing_db(db_file: Path, tmp_path: Path) -> None:
    assert (
        runner.invoke(app, ["images", "check", "--db", str(db_file), "--size", "x"]).exit_code != 0
    )
    assert runner.invoke(app, ["images", "check", "--db", str(tmp_path / "no.db")]).exit_code == 1
