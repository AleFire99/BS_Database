"""``bsdb deck validate`` (#234)."""

import json
import sqlite3
from pathlib import Path

from deck_support import DECKS, build_deck_db
from typer.testing import CliRunner, Result

from bs_database.cli import app

runner = CliRunner()


def _db(tmp_path: Path) -> Path:
    path = tmp_path / "deck.db"
    build_deck_db(path).close()
    return path


def _run(db: Path, deck: str, *extra: str) -> Result:
    return runner.invoke(app, ["deck", "validate", str(DECKS / deck), "--db", str(db), *extra])


def test_help_lists_the_command() -> None:
    result = runner.invoke(app, ["deck", "validate", "--help"])
    assert result.exit_code == 0
    assert "--db" in result.output and "--json" in result.output


def test_legal_deck_exits_0(tmp_path: Path) -> None:
    result = _run(_db(tmp_path), "legal_eternal.toml")
    assert result.exit_code == 0, result.output
    assert "format eternal, 57 cards" in result.output
    assert "OK" in result.output


def test_violations_exit_1_and_json(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    result = _run(_db(tmp_path), "too_many_copies.toml", "--json", str(out))
    assert result.exit_code == 1
    assert "[too_many_copies]" in result.output
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["format"] == "eternal"
    assert report["legal"] is False
    assert report["total"] == 46
    assert report["violations"][0]["code"] == "too_many_copies"
    assert report["violations"][0]["numbers"] == ["LIM-1"]


def test_json_for_a_legal_deck(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    assert _run(_db(tmp_path), "legal_standard.toml", "--json", str(out)).exit_code == 0
    assert json.loads(out.read_text(encoding="utf-8"))["violations"] == []


def test_bad_deck_file_exits_2(tmp_path: Path) -> None:
    result = _run(_db(tmp_path), "bad_format.toml")
    assert result.exit_code == 2
    assert "format" in result.output


def test_missing_database_exits_2(tmp_path: Path) -> None:
    result = _run(tmp_path / "none.db", "legal_eternal.toml")
    assert result.exit_code == 2
    assert "database not found" in result.output


def test_database_without_the_view_exits_2(tmp_path: Path) -> None:
    old = tmp_path / "old.db"
    sqlite3.connect(old).close()
    result = _run(old, "legal_eternal.toml")
    assert result.exit_code == 2
    assert "1.1.0" in result.output
