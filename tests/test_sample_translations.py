"""Tests for ``tests/tools/sample_translations.py`` (#161), on a tiny fixture database."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "tools"))

import sample_translations as st  # noqa: E402

from bs_database.schema import load_schema_sql  # noqa: E402

TOOL = Path(__file__).parent / "tools" / "sample_translations.py"
SHORT = "あ" * 10
MEDIUM = "い" * 60
LONG = "う" * 130


def make_db(path: Path) -> Path:
    """Spirits: 6 short, 6 medium; magics: 1 short, 3 long; plus a failed and a pending effect."""
    conn = sqlite3.connect(path)
    conn.executescript(load_schema_sql())
    conn.executemany(
        "INSERT INTO card_types (id, code, name) VALUES (?, ?, ?)",
        [(1, "spirit", "Spirit"), (2, "magic", "Magic")],
    )
    conn.execute("INSERT INTO effect_kinds (id, code, name) VALUES (1, 'effect', 'Effect')")
    specs = [(1, SHORT)] * 6 + [(1, MEDIUM)] * 6 + [(2, SHORT)] + [(2, LONG)] * 3
    for i, (ctype, text) in enumerate(specs, 1):
        conn.execute(
            "INSERT INTO cards (id, card_type_id, cost, name_jp) VALUES (?, ?, 1, ?)",
            (i, ctype, f"card{i}"),
        )
        conn.execute("INSERT INTO card_numbers (number, card_id) VALUES (?, ?)", (f"X-{i:03d}", i))
        conn.execute(
            "INSERT INTO card_effects (card_id, position, effect_kind_id, text_jp, text_en,"
            " en_status_id) VALUES (?, 1, 1, ?, ?, 2)",
            (i, text, f"en {i}"),
        )
    for card_id, status, text_en in [(1, 4, None), (2, 1, None)]:  # failed, pending: not sampled
        conn.execute(
            "INSERT INTO card_effects (card_id, position, effect_kind_id, text_jp, text_en,"
            " en_status_id) VALUES (?, 2, 1, ?, ?, ?)",
            (card_id, SHORT, text_en, status),
        )
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return make_db(tmp_path / "t.db")


def test_draw_is_deterministic_and_machine_only(db: Path) -> None:
    rows, meta = st.draw(db, seed=7, n=8)
    assert rows == st.draw(db, seed=7, n=8)[0]
    assert rows != st.draw(db, seed=8, n=8)[0]
    assert meta["population"] == 16
    assert [r["id"] for r in rows] == [f"S{i:03d}" for i in range(1, 9)]
    assert all(r["text_en"].startswith("en ") for r in rows)


def test_quotas_sum_to_n_and_respect_floor_and_size(db: Path) -> None:
    _, meta = st.draw(db, seed=1, n=8)
    quotas = {(s["card_type"], s["band"]): s["sample"] for s in meta["strata"]}
    assert sum(quotas.values()) == 8
    assert quotas[("magic", "<40")] == 1  # smaller than the floor: the whole stratum
    assert quotas[("magic", ">=120")] >= 2
    assert all(s["sample"] <= s["population"] for s in meta["strata"])


def test_n_larger_than_population_takes_everything(db: Path) -> None:
    rows, _ = st.draw(db, seed=1, n=200)
    assert len(rows) == 16


def test_allocate_exact_total() -> None:
    sizes = {("a", "<40"): 900, ("b", "<40"): 90, ("c", "<40"): 9, ("d", "<40"): 1}
    quota = st.allocate(sizes, 200)
    assert sum(quota.values()) == 200
    assert quota[("d", "<40")] == 1
    assert quota[("c", "<40")] >= 2 and quota[("b", "<40")] >= 2


def graded(rows: list[dict[str, str]], bad: int) -> list[dict[str, str]]:
    out = [dict(r) for r in rows]
    for i, r in enumerate(out):
        r["verdict"], r["defect"] = ("bad", "term") if i < bad else ("ok", "")
    return out


def test_validate_rejects_ungraded_and_unknown_defect(db: Path) -> None:
    rows, _ = st.draw(db, seed=1, n=4)
    assert any("verdict" in e for e in st.validate(rows))
    ok = graded(rows, 0)
    assert st.validate(ok) == []
    ok[0].update(verdict="bad", defect="nonsense")
    assert any("defect" in e for e in st.validate(ok))
    ok[0].update(verdict="bad", defect="")
    assert any("defect" in e for e in st.validate(ok))
    ok[0].update(verdict="ok", defect="term")
    assert any("empty defect" in e for e in st.validate(ok))


def test_render_score_ok_percent_and_failed_rate(db: Path) -> None:
    rows, _ = st.draw(db, seed=1, n=8)
    text, passed = st.render_score(graded(rows, 1), None)  # 7/8 = 87.5%
    assert passed and "87.5%" in text and "| term | 1 |" in text
    text, passed = st.render_score(graded(rows, 2), None)  # 75%
    assert not passed and "FAIL" in text
    report = {"translation": {"effects": {"failed": 3, "distinct": 100}}}
    text, passed = st.render_score(graded(rows, 0), report)
    assert not passed and "3.00%" in text
    report["translation"]["effects"]["failed"] = 1
    assert st.render_score(graded(rows, 0), report)[1]


def test_cli_round_trip(db: Path, tmp_path: Path) -> None:
    out = tmp_path / "sheet.csv"
    run = subprocess.run(
        [sys.executable, str(TOOL), "sample", str(db), "--n", "8", "--out", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Wrote 8 rows" in run.stdout
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")
    meta = json.loads(out.with_suffix(".meta.json").read_text(encoding="utf-8"))
    assert meta["seed"] == 161 and meta["n"] == 8
    first = subprocess.run(
        [sys.executable, str(TOOL), "score", str(out)], capture_output=True, text=True
    )
    assert first.returncode == 1 and "verdict" in first.stderr
    rows = graded(st.read_sheet(out), 1)
    st.write_sheet(rows, meta, out)
    done = subprocess.run(
        [sys.executable, str(TOOL), "score", str(out)], capture_output=True, text=True
    )
    assert done.returncode == 0 and "87.5%" in done.stdout
