"""Run the quality rules on an open connection (#122)."""

import sqlite3
from collections.abc import Sequence

from bs_database.build.quality.model import MAX_EXAMPLES, Finding, FindingRow, Rule
from bs_database.build.quality.rules import RULES
from bs_database.build.quality.text import register


def _example(value: object) -> str:
    return " ".join(str(value).split())


def run_rules(
    conn: sqlite3.Connection,
    rules: Sequence[Rule] = RULES,
    rows_out: list[FindingRow] | None = None,
) -> list[Finding]:
    """One finding per rule that has violations, in the order of ``rules``.

    Every violating row is appended to ``rows_out`` when given (for the ``findings`` table).
    """
    register(conn)
    findings: list[Finding] = []
    for rule in rules:
        rows = conn.execute(rule.sql).fetchall()
        if rows_out is not None:
            rows_out.extend(FindingRow(rule.id, r[1], r[2], r[3], _example(r[0])) for r in rows)
        if rows:
            examples = tuple(_example(r[0]) for r in rows[:MAX_EXAMPLES])
            findings.append(
                Finding(rule.id, rule.severity, "rule", rule.title, len(rows), examples)
            )
    return findings
