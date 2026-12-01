"""Draw and score the stratified review sample of machine-translated effect texts (#161).

Usage::

    uv run python tests/tools/sample_translations.py sample DB --seed 161 --n 200 \
        --out data/review/translation_sample.csv
    uv run python tests/tools/sample_translations.py score data/review/translation_sample.csv \
        [--report data/normalized/_report.json] [--bar 85] [--max-failed 2]

``sample`` reads a built database read-only and draws ``card_effects`` rows whose English text
is ``machine`` translated. Strata are card type x length band of the Japanese text; the
allocation is proportional with a floor of 2 per stratum (capped at its size) and sums to N.
The draw is deterministic for a seed. It writes a UTF-8 (BOM) CSV for the owner to grade, plus
``<out stem>.meta.json`` with the database name, seed, N and the strata table.

The owner fills ``verdict`` (``ok`` or ``bad``) and, for ``bad`` rows, one ``defect`` class.
``score`` validates the sheet and prints markdown: ok% against the bar (of graded machine
rows) and, with ``--report``, the failed share of distinct effect texts against its limit.
"""

import argparse
import csv
import json
import random
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

BANDS = ("<40", "40-119", ">=120")
DEFECTS = ("term", "meaning", "order", "untranslated", "truncated", "symbol", "other")
VERDICTS = ("ok", "bad")
COLUMNS = (
    "id",
    "card_number",
    "card_name",
    "card_type",
    "band",
    "text_jp",
    "text_en",
    "verdict",
    "defect",
    "note",
)
FLOOR = 2
DEFAULT_BAR = 85.0
DEFAULT_MAX_FAILED = 2.0

Stratum = tuple[str, str]

QUERY = """
SELECT e.id, (SELECT MIN(n.number) FROM card_numbers n WHERE n.card_id = c.id),
       c.name_jp, t.code, e.text_jp, e.text_en
FROM card_effects e
JOIN cards c ON c.id = e.card_id
JOIN card_types t ON t.id = c.card_type_id
JOIN translation_statuses s ON s.id = e.en_status_id
WHERE s.code = 'machine' AND e.text_en IS NOT NULL
ORDER BY e.id
"""


def band(text_jp: str) -> str:
    """Length band of a Japanese text."""
    n = len(text_jp)
    return BANDS[0] if n < 40 else BANDS[1] if n < 120 else BANDS[2]


def allocate(sizes: dict[Stratum, int], n: int, floor: int = FLOOR) -> dict[Stratum, int]:
    """Proportional quota per stratum with a floor, exactly ``n`` in total (or all rows)."""
    total = sum(sizes.values())
    if total <= n:
        return dict(sizes)
    exact = {k: n * v / total for k, v in sizes.items()}
    quota = {k: min(v, max(floor, int(exact[k]))) for k, v in sizes.items()}
    while sum(quota.values()) < n:  # largest remainder first
        room = [k for k in sizes if quota[k] < sizes[k]]
        quota[max(sorted(room), key=lambda k: exact[k] - quota[k])] += 1
    while sum(quota.values()) > n:  # take from the most over-allocated, never below the floor
        spare = [k for k in sizes if quota[k] > min(floor, sizes[k])]
        spare = spare or [k for k in sizes if quota[k] > 0]  # n below the floors: relax them
        quota[max(sorted(spare), key=lambda k: quota[k] - exact[k])] -= 1
    return quota


def draw(db: Path, seed: int, n: int) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Draw the sample rows (ordered by stratum, then card number) and the meta record."""
    conn = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        population = conn.execute(QUERY).fetchall()
    finally:
        conn.close()
    strata: dict[Stratum, list[tuple[Any, ...]]] = {}
    for row in population:
        strata.setdefault((row[3], band(row[4])), []).append(row)
    quota = allocate({k: len(v) for k, v in strata.items()}, n)
    rng = random.Random(seed)
    picked: list[tuple[Stratum, tuple[Any, ...]]] = []
    for key in sorted(strata, key=lambda k: (k[0], BANDS.index(k[1]))):
        chosen = sorted(rng.sample(strata[key], quota[key]), key=lambda r: (r[1] or "", r[0]))
        picked += [(key, r) for r in chosen]
    rows = [
        {
            "id": f"S{i:03d}",
            "card_number": r[1] or "",
            "card_name": r[2],
            "card_type": key[0],
            "band": key[1],
            "text_jp": r[4],
            "text_en": r[5],
            "verdict": "",
            "defect": "",
            "note": "",
        }
        for i, (key, r) in enumerate(picked, 1)
    ]
    meta = {
        "db": db.name,
        "seed": seed,
        "n": len(rows),
        "population": len(population),
        "strata": [
            {"card_type": k[0], "band": k[1], "population": len(strata[k]), "sample": quota[k]}
            for k in sorted(strata, key=lambda k: (k[0], BANDS.index(k[1])))
        ],
    }
    return rows, meta


def write_sheet(rows: list[dict[str, str]], meta: dict[str, Any], out: Path) -> Path:
    """Write the CSV (UTF-8 with BOM) and its ``.meta.json`` sidecar; return the sidecar path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    sidecar = out.with_suffix(".meta.json")
    sidecar.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sidecar


def read_sheet(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def validate(rows: list[dict[str, str]]) -> list[str]:
    """Problems that stop scoring: missing columns, ungraded rows, unknown or missing defects."""
    if not rows:
        return ["the sheet has no rows"]
    missing = [c for c in COLUMNS if c not in rows[0]]
    if missing:
        return [f"missing columns: {', '.join(missing)}"]
    errors: list[str] = []
    for r in rows:
        verdict, defect = r["verdict"].strip(), r["defect"].strip()
        if verdict not in VERDICTS:
            errors.append(f"{r['id']}: verdict must be ok or bad, got {verdict!r}")
        elif verdict == "bad" and defect not in DEFECTS:
            errors.append(
                f"{r['id']}: bad row needs a defect in {', '.join(DEFECTS)}, got {defect!r}"
            )
        elif verdict == "ok" and defect:
            errors.append(f"{r['id']}: ok row must have an empty defect, got {defect!r}")
    return errors


def render_score(
    rows: list[dict[str, str]],
    report: dict[str, Any] | None,
    bar: float = DEFAULT_BAR,
    max_failed: float = DEFAULT_MAX_FAILED,
) -> tuple[str, bool]:
    """Markdown summary and whether the bars are met (the failed bar only with a report)."""
    total = len(rows)
    ok = sum(r["verdict"].strip() == "ok" for r in rows)
    ok_pct = 100 * ok / total
    passed = ok_pct >= bar
    lines = [
        f"- Graded machine rows: {total}; ok: {ok} ({ok_pct:.1f}%), bad: {total - ok}.",
        f"- Bar: ok >= {bar:g}% of graded machine rows: **{'pass' if passed else 'FAIL'}**.",
    ]
    if report is not None:
        eff = report["translation"]["effects"]
        failed_pct = 100 * eff["failed"] / eff["distinct"] if eff["distinct"] else 0.0
        failed_ok = failed_pct < max_failed
        passed = passed and failed_ok
        lines.append(
            f"- Failed effect texts: {eff['failed']} of {eff['distinct']} distinct "
            f"({failed_pct:.2f}%), limit < {max_failed:g}%: **{'pass' if failed_ok else 'FAIL'}**."
        )
    defects = Counter(r["defect"].strip() for r in rows if r["verdict"].strip() == "bad")
    lines += ["", "| Defect | Rows |", "| --- | ---: |"]
    lines += [f"| {d} | {defects[d]} |" for d in DEFECTS]
    by_stratum: dict[Stratum, list[int]] = {}
    for r in rows:
        counts = by_stratum.setdefault((r["card_type"], r["band"]), [0, 0])
        counts[0] += r["verdict"].strip() == "ok"
        counts[1] += 1
    lines += ["", "| Card type | Band | Ok | Rows |", "| --- | --- | ---: | ---: |"]
    for (ctype, bnd), (s_ok, s_total) in sorted(
        by_stratum.items(), key=lambda kv: (kv[0][0], BANDS.index(kv[0][1]))
    ):
        lines.append(f"| {ctype} | {bnd} | {s_ok} | {s_total} |")
    return "\n".join(lines) + "\n", passed


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    p_sample = sub.add_parser("sample", help="draw the stratified sample from a built database")
    p_sample.add_argument("db", type=Path)
    p_sample.add_argument("--seed", type=int, default=161)
    p_sample.add_argument("--n", type=int, default=200)
    p_sample.add_argument("--out", type=Path, default=Path("data/review/translation_sample.csv"))
    p_score = sub.add_parser("score", help="validate a graded sheet and print the results")
    p_score.add_argument("sheet", type=Path)
    p_score.add_argument("--report", type=Path, help="normalize _report.json for the failed rate")
    p_score.add_argument("--bar", type=float, default=DEFAULT_BAR)
    p_score.add_argument("--max-failed", type=float, default=DEFAULT_MAX_FAILED)
    args = parser.parse_args(argv[1:])

    if args.command == "sample":
        if not args.db.is_file():
            print(f"error: no such file: {args.db}", file=sys.stderr)
            return 1
        rows, meta = draw(args.db, args.seed, args.n)
        sidecar = write_sheet(rows, meta, args.out)
        print(f"Wrote {len(rows)} rows to {args.out} and {sidecar}")
        return 0

    if not args.sheet.is_file():
        print(f"error: no such file: {args.sheet}", file=sys.stderr)
        return 1
    rows = read_sheet(args.sheet)
    errors = validate(rows)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    report = json.loads(args.report.read_text(encoding="utf-8")) if args.report else None
    text, passed = render_score(rows, report, args.bar, args.max_failed)
    print(text, end="")
    return 0 if passed else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
