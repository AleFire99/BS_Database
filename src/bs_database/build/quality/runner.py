"""Run the quality rules on an open connection (#122)."""

import sqlite3
from collections.abc import Sequence

from bs_database.build.quality.image_check import ensure_table
from bs_database.build.quality.model import MAX_EXAMPLES, Finding, FindingRow, Rule
from bs_database.build.quality.regulation_inputs import ensure_table as ensure_regulation_inputs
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
    ensure_regulation_inputs(conn)  # rules Q044 and Q045 read it; empty outside a build
    ensure_table(conn)  # the dead-URL rule joins it; empty without a check report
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


def store_findings(
    conn: sqlite3.Connection, rules: Sequence[Rule], rows: Sequence[FindingRow]
) -> None:
    """Write one ``quality_rules`` row per rule that ran and one ``findings`` row per violation."""
    conn.executemany(
        "INSERT INTO quality_rules (id, severity, title) VALUES (?, ?, ?)",
        [(r.id, r.severity.value, r.title) for r in rules],
    )
    conn.executemany(
        "INSERT INTO findings (rule_id, entity_kind, entity_id, card_id, example)"
        " VALUES (?, ?, ?, ?, ?)",
        [(r.rule_id, r.entity_kind, r.entity_id, r.card_id, r.example) for r in rows],
    )
