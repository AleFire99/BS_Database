"""Every quality rule has a failing case, and the clean data set triggers none (#122)."""

import sqlite3
from collections.abc import Callable

import pytest
from quality_support import clean_db

from bs_database.build.quality import RULES, Severity, rule, run_rules
from bs_database.build.quality.text import register

Mutation = Callable[[sqlite3.Connection], None]


def _sql(*statements: str) -> Mutation:
    def mutate(conn: sqlite3.Connection) -> None:
        for statement in statements:
            conn.execute(statement)

    return mutate


# rule id -> a mutation of the clean data set that makes exactly that rule fire
FAILING: dict[str, Mutation] = {
    "Q001": _sql("INSERT INTO card_numbers (number, card_id) VALUES ('X-1', 99)"),
    "Q002": _sql(
        "INSERT INTO cards (id, card_type_id, cost, name_jp) VALUES (2, 2, 1, 'マジック')"
    ),
    "Q003": _sql("INSERT INTO card_numbers (number, card_id) VALUES ('BS01-002', 1)"),
    "Q004": _sql("UPDATE cards SET name_jp = ' '"),
    "Q005": _sql("UPDATE card_effects SET text_jp = '' WHERE id = 1"),
    "Q006": _sql("UPDATE products SET name_jp = ''"),
    "Q007": _sql("DELETE FROM card_effect_levels", "DELETE FROM card_levels"),
    "Q008": _sql("INSERT INTO brave_details (card_id) VALUES (1)"),
    "Q009": _sql("DELETE FROM card_colors"),
    "Q010": _sql("DELETE FROM card_source_pages"),
    "Q011": _sql(
        "INSERT INTO cards (id, card_type_id, cost, name_jp) VALUES (2, 1, 1, 'もう一枚')",
        "INSERT INTO card_levels (id, card_id, level) VALUES (3, 2, 1)",
        "INSERT INTO card_effect_levels (card_effect_id, card_level_id) VALUES (2, 3)",
    ),
    "Q012": _sql("UPDATE card_effects SET position = 5 WHERE id = 2"),
    "Q013": _sql("DELETE FROM card_effect_levels"),
    "Q014": _sql("UPDATE cards SET cost = 51"),
    "Q015": _sql("UPDATE card_levels SET level = 11 WHERE id = 2"),
    "Q016": _sql("UPDATE card_levels SET cores = 31 WHERE id = 2"),
    "Q017": _sql("UPDATE card_levels SET battle_points = 1000000 WHERE id = 2"),
    "Q018": _sql("UPDATE card_symbols SET count = 10"),
    "Q019": _sql("UPDATE products SET release_date = '2026-13-01'"),
    "Q020": _sql("UPDATE families SET en_status_id = 1"),
    "Q021": _sql("UPDATE families SET name_en = NULL, en_source_id = NULL"),
    "Q022": _sql("UPDATE families SET en_source_id = NULL"),
    "Q023": _sql(
        "UPDATE products SET code = NULL",
        "INSERT INTO products (id, name_jp, product_type_id) VALUES (2, 'ブースター', 1)",
    ),
    "Q024": _sql("UPDATE card_effects SET text_en = 'Draw <k id=3/> cards' WHERE id = 1"),
    "Q025": _sql("DELETE FROM notices WHERE kind = 'credit'"),
    "Q030": _sql("UPDATE cards SET name_en = NULL"),
    "Q031": _sql("UPDATE products SET name_en = NULL"),
    "Q032": _sql("UPDATE families SET name_en = NULL"),
    "Q033": _sql("INSERT INTO families (id, name_jp) VALUES (2, '孤児')"),
    "Q034": _sql("INSERT INTO keywords (id, code, name) VALUES (2, 'orphan', 'Orphan')"),
    "Q036": _sql("UPDATE card_levels SET battle_points = NULL WHERE id = 2"),
    "Q037": _sql("UPDATE card_levels SET cores = 0 WHERE id = 2"),
    "Q038": _sql(
        "INSERT INTO source_pages (id, source_id, url, fetched_at, content_sha256, parser_version)"
        " VALUES (2, 1, 'https://example.test/orphan', '2026-01-01T00:00:00Z', 'b', '2.1.0')"
    ),
    "Q039": _sql("UPDATE card_levels SET level = 4 WHERE id = 2"),
    "Q040": _sql("UPDATE printings SET note_jp = '新規イラスト「」' WHERE id = 1"),
    "Q041": _sql("UPDATE card_effects SET text_en = 'Draw ドロー cards' WHERE id = 1"),
    "Q042": _sql("UPDATE card_effects SET text_en = NULL, en_source_id = NULL, en_status_id = 4"),
    "Q043": _sql(
        "INSERT INTO image_check (url, outcome) VALUES ('https://example.test/1.png', 'not_found')"
    ),
    "Q044": _sql(
        "UPDATE cards SET deck_name_key = 'スピリット'",
        "INSERT INTO cards (id, card_type_id, cost, name_jp, deck_name_key)"
        " VALUES (2, 1, 3, 'スピリット', 'スピリット')",
        "INSERT INTO regulation_inputs VALUES (1, 'スピリット', 'type_mark', 'limited', 2)",
    ),
    "Q057": _sql(
        "UPDATE cards SET deck_name_key = 'スピリット'",
        "INSERT INTO card_regulations (deck_name_key, format_id, status, max_copies, source)"
        " VALUES ('スピリット', 1, 'limited', 2, 'type_mark'),"
        " ('スピリット', 1, 'limited', 1, 'card_text')",
    ),
    "Q050": _sql("UPDATE card_effects SET text_en = NULL WHERE id = 1"),
    "Q051": _sql("UPDATE card_effects SET text_jp = 'Lv1-2『召喚時』効果' WHERE id = 2"),
    "Q052": _sql("UPDATE card_colors SET color_id = 2"),
    "Q053": _sql(
        "INSERT INTO card_numbers (id, number, card_id) VALUES (2, 'BS01-002', 1)",
        "INSERT INTO printings (id, card_number_id, product_id) VALUES (2, 2, 1)",
    ),
    "Q054": _sql("DELETE FROM printing_images"),
    "Q055": _sql(
        "DELETE FROM card_effect_levels",
        "DELETE FROM card_effect_keywords",
        "DELETE FROM card_effects",
    ),
    "Q056": _sql(
        "INSERT INTO card_regulations (deck_name_key, format_id, status, max_copies, source,"
        " as_of) VALUES ('スピリット', 1, 'banned', 0, 'type_mark', '2026-01-01')"
    ),
}


def test_clean_data_set_has_no_findings() -> None:
    assert run_rules(clean_db()) == []


def test_every_rule_has_a_failing_case() -> None:
    assert sorted(FAILING) == sorted(r.id for r in RULES)


def test_rule_ids_are_unique_and_follow_the_severity_ranges() -> None:
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids))
    ranges = {
        Severity.ERROR: range(1, 30),
        Severity.WARNING: range(30, 50),
        Severity.INFO: range(50, 100),
    }
    for r in RULES:
        assert r.id.startswith("Q") and int(r.id[1:]) in ranges[r.severity], r.id


@pytest.mark.parametrize("rule_id", sorted(FAILING))
def test_rule_fires_on_its_failing_case(rule_id: str) -> None:
    conn = clean_db()
    FAILING[rule_id](conn)
    findings = run_rules(conn)
    assert rule_id in {f.id for f in findings}
    assert all(f.count >= 1 and f.examples for f in findings)


def test_examples_are_capped_and_the_count_is_complete() -> None:
    conn = clean_db()
    for i in range(5):
        conn.execute(f"INSERT INTO card_numbers (number, card_id) VALUES ('X-{i}', 99)")
    (finding,) = [f for f in run_rules(conn) if f.id == "Q001"]
    assert finding.count == 5
    assert len(finding.examples) == 3


@pytest.mark.parametrize(
    "mutation",
    [
        _sql("UPDATE card_reductions SET count = 10"),
        _sql(
            "UPDATE card_symbols SET count = 5",
            "INSERT INTO card_symbols (card_id, symbol_id, count) VALUES (1, 2, 5)",
        ),
        _sql("UPDATE products SET release_date = '26-1-1'"),
        _sql("UPDATE source_pages SET fetched_at = 'yesterday'"),
        _sql("UPDATE schema_meta SET built_at = 'now'"),
    ],
)
def test_range_and_date_variants_fire_too(mutation: Mutation) -> None:
    conn = clean_db()
    conn.execute(
        "INSERT INTO schema_meta (id, schema_version, data_version, built_at, generator)"
        " VALUES (1, '0.1.0', 'dev', '2026-01-01T00:00:00Z', 'test')"
    )
    mutation(conn)
    assert {f.id for f in run_rules(conn)} & {"Q014", "Q016", "Q017", "Q018", "Q019"}


def test_the_range_boundaries_pass() -> None:
    conn = clean_db()
    conn.execute("UPDATE cards SET cost = 50")
    conn.execute(
        "UPDATE card_levels SET level = 10, cores = 30, battle_points = 999999 WHERE id = 2"
    )
    conn.execute("UPDATE card_symbols SET count = 9")
    conn.execute("UPDATE card_reductions SET count = 9")
    conn.execute("UPDATE card_levels SET cores = NULL, battle_points = NULL WHERE id = 1")
    assert [f for f in run_rules(conn) if f.id in {"Q014", "Q015", "Q016", "Q017", "Q018"}] == []


def test_flavor_provenance_is_checked_apart_from_the_name() -> None:
    conn = clean_db()
    conn.execute("UPDATE cards SET flavor_en_status_id = 3")  # machine, no flavor text
    (finding,) = [f for f in run_rules(conn) if f.id == "Q021"]
    assert finding.examples == ("card flavor 1",)
    conn = clean_db()
    conn.execute("UPDATE cards SET flavor_text_en = 'A hound.', flavor_en_source_id = 3")
    assert {f.id for f in run_rules(conn)} & {"Q020", "Q021", "Q022"} == {"Q020"}


def _fired(rule_id: str, *statements: str) -> bool:
    conn = clean_db()
    for statement in statements:
        conn.execute(statement)
    return rule_id in {f.id for f in run_rules(conn)}


@pytest.mark.parametrize(
    "residue", ["<k id=3>x</k>", "a </k> b", "x <k/> y", "x ⟦1⟧ y", "pay {0} now", "pay {12}"]
)
def test_q024_flags_each_placeholder_form_in_any_status(residue: str) -> None:
    for status in (2, 3):  # machine, reviewed
        assert _fired(
            "Q024",
            f"UPDATE card_effects SET text_en = '{residue}', en_status_id = {status} WHERE id = 1",
        )


@pytest.mark.parametrize(
    "update",
    [
        "UPDATE cards SET name_en = 'A {0}' WHERE id = 1",
        "UPDATE cards SET flavor_text_en = 'A <k' WHERE id = 1",
        "UPDATE cards SET card_class_en = 'A />' WHERE id = 1",
        "UPDATE card_effects SET timing_en = 'A ⟦' WHERE id = 1",
        "UPDATE products SET name_en = 'A {3}'",
        "UPDATE families SET name_en = 'A </k>'",
    ],
)
def test_q024_covers_every_english_column(update: str) -> None:
    assert _fired("Q024", update)


def test_q024_ignores_plain_braces_and_angle_brackets() -> None:
    assert not _fired("Q024", "UPDATE card_effects SET text_en = 'a {x} <b> c' WHERE id = 1")


def test_q024_is_case_sensitive_so_names_like_kai_pass() -> None:
    # Real card names carry <Kai> (改); tokens are lowercase only (ADR 0012).
    assert not _fired("Q024", "UPDATE cards SET name_en = 'Kiryu <Kai>' WHERE id = 1")


def test_q024_covers_the_condition_texts() -> None:
    assert _fired(
        "Q024",
        "INSERT INTO brave_details (card_id, fusion_condition_en, en_status_id)"
        " VALUES (1, '{0}', 2)",
    )
    assert _fired(
        "Q024",
        "INSERT INTO ultimate_details (card_id, summon_condition_en, en_status_id)"
        " VALUES (1, '⟦1⟧', 2)",
    )


@pytest.mark.parametrize(
    ("text", "fires"),
    [
        ("Draw ドロー cards", True),
        ("Draw ﾄﾞﾛｰ cards", True),
        ("Draw 【ドロー】 cards", False),
        ("Draw 「ドロー」 cards", False),
        ("Draw 『When 「ドロー」 here』 cards", False),
        ("Draw 『ドロー』 ドロー", True),
        ("Plain English", False),
    ],
)
def test_q041_counts_only_japanese_outside_brackets(text: str, fires: bool) -> None:
    assert _fired("Q041", f"UPDATE card_effects SET text_en = '{text}' WHERE id = 1") is fires


def test_q041_applies_to_machine_text_only() -> None:
    update = "UPDATE card_effects SET text_en = 'ドロー', en_status_id = {} WHERE id = 1"
    assert _fired("Q041", update.format(2))
    assert not _fired("Q041", update.format(3))  # reviewed


def test_q041_covers_names() -> None:
    assert _fired("Q041", "UPDATE families SET name_en = 'ドラゴン', en_status_id = 2")


def test_q021_pins_empty_machine_effect_text_and_conditions() -> None:
    assert _fired(
        "Q021", "UPDATE card_effects SET text_en = NULL, en_source_id = NULL WHERE id = 1"
    )
    assert _fired("Q021", "UPDATE card_effects SET text_en = ' ' WHERE id = 1")
    assert _fired("Q021", "INSERT INTO brave_details (card_id, en_status_id) VALUES (1, 2)")
    assert _fired("Q021", "INSERT INTO ultimate_details (card_id, en_status_id) VALUES (1, 2)")


def _effects(failed: int, total: int) -> list[str]:
    rows = ["DELETE FROM card_effect_levels", "DELETE FROM card_effect_keywords"]
    rows.append("DELETE FROM card_effects")
    for i in range(total):
        status = 4 if i < failed else 2
        en = "NULL" if i < failed else "'Text'"
        source = "NULL" if i < failed else "5"
        rows.append(
            "INSERT INTO card_effects (id, card_id, position, effect_kind_id, text_jp, text_en,"
            f" en_source_id, en_status_id) VALUES ({i + 1}, 1, {i + 1}, 2, 'x', {en}, {source},"
            f" {status})"
        )
    return rows


@pytest.mark.parametrize(
    ("failed", "total", "fires"), [(0, 50, False), (1, 50, False), (2, 50, True)]
)
def test_q042_fires_only_above_two_percent(failed: int, total: int, fires: bool) -> None:
    assert _fired("Q042", *_effects(failed, total)) is fires


def test_q042_is_quiet_without_effects() -> None:
    assert not _fired(
        "Q042",
        "DELETE FROM card_effect_levels",
        "DELETE FROM card_effect_keywords",
        "DELETE FROM card_effects",
    )


def test_every_rule_returns_the_four_column_contract() -> None:
    conn = clean_db()
    register(conn)
    for r in RULES:
        cursor = conn.execute(r.sql)
        names = [d[0] for d in cursor.description]
        assert len(names) == 4, r.id


def _first_row(rule_id: str, mutation: Mutation) -> tuple[object, ...]:
    conn = clean_db()
    mutation(conn)
    register(conn)
    return tuple(conn.execute(rule(rule_id).sql).fetchall()[0][1:])


@pytest.mark.parametrize(
    ("rule_id", "expected"),
    [
        ("Q002", ("card", 2, 2)),
        ("Q003", ("card_number", 2, 1)),
        ("Q005", ("effect", 1, 1)),
        ("Q006", ("product", 1, None)),
        ("Q015", ("card_level", 2, 1)),
        ("Q019", ("product", 1, None)),
        ("Q032", ("family", 1, None)),
        ("Q034", ("keyword", 2, None)),
        ("Q038", ("source_page", 2, None)),
        ("Q040", ("printing", 1, 1)),
        ("Q042", (None, None, None)),
        ("Q043", ("printing_image", 1, 1)),
        ("Q050", ("effect", 1, 1)),
        ("Q053", ("printing", 2, 1)),
    ],
)
def test_entity_columns_point_at_the_offending_row(
    rule_id: str, expected: tuple[object, ...]
) -> None:
    assert _first_row(rule_id, FAILING[rule_id]) == expected


def test_mixed_kind_rules_use_the_kind_of_each_branch() -> None:
    conn = clean_db()
    conn.execute("UPDATE cards SET card_class_en = 'A {0}' WHERE id = 1")
    conn.execute("UPDATE card_effects SET timing_en = 'A ⟦' WHERE id = 2")
    conn.execute("UPDATE products SET name_en = 'A {3}'")
    register(conn)
    rows = conn.execute(rule("Q024").sql).fetchall()
    assert rows == [
        ("card class 1", "card", 1, 1),
        ("effect timing 2", "effect", 2, 1),
        ("product 1", "product", 1, None),
    ]


def test_q019_schema_meta_row_is_an_aggregate() -> None:
    conn = clean_db()
    conn.execute(
        "INSERT INTO schema_meta (id, schema_version, data_version, built_at, generator)"
        " VALUES (1, '0.1.0', 'dev', 'now', 'test')"
    )
    register(conn)
    assert conn.execute(rule("Q019").sql).fetchall() == [
        ("schema_meta built_at now", None, None, None)
    ]
