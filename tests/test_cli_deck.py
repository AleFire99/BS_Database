"""``bsdb deck validate`` (#234)."""

import json
import re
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
    # Rich may color the help on CI, splitting "--db" with ANSI codes: strip them first.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    assert "--db" in plain and "--json" in plain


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


def test_json_with_a_bad_database_exits_2_and_writes_nothing(tmp_path: Path) -> None:
    bad = tmp_path / "bad.db"
    bad.write_text("not a database", encoding="utf-8")
    out = tmp_path / "r.json"
    result = _run(bad, "legal_eternal.toml", "--json", str(out))
    assert result.exit_code == 2
    assert not out.exists()


def test_directory_and_non_utf8_deck_exit_2(tmp_path: Path) -> None:
    db = _db(tmp_path)
    for target in (tmp_path, tmp_path / "latin.toml"):
        if target.name == "latin.toml":
            target.write_bytes(b"\xe9\xff")
        result = runner.invoke(app, ["deck", "validate", str(target), "--db", str(db)])
        assert result.exit_code == 2
        assert "cannot read" in result.output


def test_unwritable_json_exits_2(tmp_path: Path) -> None:
    result = _run(_db(tmp_path), "legal_eternal.toml", "--json", str(tmp_path / "no" / "r.json"))
    assert result.exit_code == 2
    assert "cannot write" in result.output


def test_database_path_with_special_characters(tmp_path: Path) -> None:
    odd = tmp_path / "a#b?c%d"
    odd.mkdir()
    result = _run(_db(odd), "legal_eternal.toml")
    assert result.exit_code == 0, result.output
