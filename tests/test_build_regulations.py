"""Deck regulations and format legality in the build (#233, ADR 0017)."""

import json
from pathlib import Path

from build_support import as_document, build, golden_documents, golden_json, query

from bs_database.build.quality import Severity
from bs_database.build.reader import Document, Json
from bs_database.build.regulations import Regulation, _most_restrictive, card_regulations

NUMBER = "BS72-007"
KEY = "光爪の武芸者ヘルハウンド"


def _documents(edit: dict[str, dict[str, object]] | None = None) -> list[Document]:
    """The goldens with ``edit`` (number to entry fields) applied to the matching entries."""
    docs = []
    for doc in golden_documents():
        data = golden_json(Path(doc.path).stem)
        for entry in data["page"]["entries"]:
            changes = (edit or {}).get(entry["number"], {})
            for field, value in changes.items():
                if field == "deck_limit":
                    entry["gameplay"]["deck_limit"] = value
                else:
                    entry[field] = value
        docs.append(as_document(data, doc.path))
    return docs


def _regs(db: Path) -> list[tuple[object, ...]]:
    return query(
        db,
        "SELECT deck_name_key, f.code, status, max_copies, source, as_of FROM card_regulations r"
        " JOIN formats f ON f.id = r.format_id ORDER BY deck_name_key, source, f.id",
    )


def test_facts_of_an_entry() -> None:
    def entry(**kw: object) -> Json:
        return {"gameplay": {"deck_limit": kw.pop("deck_limit", None)}, **kw}

    assert card_regulations(entry()) == {}
    assert card_regulations(entry(banned=True, deck_limit=1)) == {
        "type_mark": Regulation("banned", 0)
    }
    assert card_regulations(entry(deck_limit=20)) == {"type_mark": Regulation("limited", 20)}
    assert card_regulations(entry(text_deck_limit={"status": "unlimited", "max_copies": None})) == {
        "card_text": Regulation("unlimited", None)
    }


def test_clean_goldens_without_marks_have_only_the_mark_limits(tmp_path: Path) -> None:
    db = tmp_path / "g.db"
    build(db, golden_documents())
    sources = {r[4] for r in _regs(db)}
    assert sources <= {"type_mark", "card_text"}
    rows = query(db, "SELECT count(*) FROM card_regulations")[0][0]
    limited = query(
        db, "SELECT count(DISTINCT deck_name_key) FROM cards WHERE deck_limit IS NOT NULL"
    )[0][0]
    assert rows >= limited * 2


def test_banned_limited_and_text_rows_in_both_formats(tmp_path: Path) -> None:
    db = tmp_path / "r.db"
    docs = _documents(
        {NUMBER: {"banned": True, "text_deck_limit": {"status": "limited", "max_copies": 5}}}
    )
    build(db, docs)
    mine = [r for r in _regs(db) if r[0] == KEY]
    assert [r[:5] for r in mine] == [
        (KEY, "standard", "limited", 5, "card_text"),
        (KEY, "eternal", "limited", 5, "card_text"),
        (KEY, "standard", "banned", 0, "type_mark"),
        (KEY, "eternal", "banned", 0, "type_mark"),
    ]
    legality = query(
        db,
        "SELECT l.format_code, l.legal, l.max_copies FROM card_format_legality l"
        " JOIN card_numbers n ON n.card_id = l.card_id WHERE n.number = ? ORDER BY 1",
        NUMBER,
    )
    assert legality == [("eternal", 0, 0), ("standard", 0, 0)]


def test_as_of_is_the_latest_fetch_date_of_the_card_pages(tmp_path: Path) -> None:
    db = tmp_path / "a.db"
    build(db, _documents({NUMBER: {"deck_limit": 2}}))
    (as_of,) = {r[5] for r in _regs(db) if r[0] == KEY}
    (fetched,) = query(
        db,
        "SELECT max(substr(p.fetched_at, 1, 10)) FROM card_numbers n"
        " JOIN card_source_pages l ON l.card_id = n.card_id"
        " JOIN source_pages p ON p.id = l.source_page_id WHERE n.number = ?",
        NUMBER,
    )
    assert as_of == fetched[0]
    assert isinstance(as_of, str) and len(as_of) == 10


def test_report_has_the_regulation_dates_and_info_rule(tmp_path: Path) -> None:
    result = build(tmp_path / "x.db", _documents({NUMBER: {"deck_limit": 2}}))
    report = json.loads((tmp_path / "x.build_report.json").read_text("utf-8"))
    regs = report["regulations"]
    assert regs["rows"] >= 2 and regs["as_of_max"] and regs["as_of_min"]
    assert "Deck regulations" in (tmp_path / "x.build_report.md").read_text("utf-8")
    info = [f for f in result.findings if f.id == "Q056"]
    assert info and info[0].severity is Severity.INFO


def test_cards_sharing_a_key_take_the_most_restrictive_and_warn(tmp_path: Path) -> None:
    docs = _documents(
        {
            NUMBER: {"deck_limit": 5},
            "BS01-117": {"name_jp": KEY, "deck_limit": 2},
        }
    )
    db = tmp_path / "c.db"
    result = build(db, docs)
    mine = [r for r in _regs(db) if r[0] == KEY]
    assert [(r[1], r[2], r[3], r[4]) for r in mine] == [
        ("standard", "limited", 2, "type_mark"),
        ("eternal", "limited", 2, "type_mark"),
    ]
    q044 = [f for f in result.findings if f.id == "Q044"]
    assert q044 and q044[0].examples == (f"{KEY} type_mark",)


def test_most_restrictive_prefers_banned_then_the_smaller_limit() -> None:
    banned, two, twenty, free = (
        Regulation("banned", 0),
        Regulation("limited", 2),
        Regulation("limited", 20),
        Regulation("unlimited", None),
    )
    assert _most_restrictive([free, twenty, two]) == two
    assert _most_restrictive([free, banned, two]) == banned
    assert _most_restrictive([free, twenty]) == twenty
