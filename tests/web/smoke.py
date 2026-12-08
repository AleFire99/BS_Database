"""Headless smoke test of the review browser (``web/``, issue #188).

A plain script, not a pytest module: it needs a browser and a running server.

    python -I tests/web/smoke.py http://127.0.0.1:8000/ --db build/fixtures.db

Needs ``playwright`` (``uv run --with playwright==<pin>``), see ``web/README.md``.
It checks the page against the fixture database and exits non-zero on failure.
"""

from __future__ import annotations

import argparse
import operator
import re
import sqlite3
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

TIMEOUT_MS = 30_000
ATTRIBUTION_SNIPPET = "unofficial fan project, not affiliated with or endorsed by BANDAI"


class SmokeFailure(Exception):
    """A smoke check failed."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def read_expected(db_path: Path) -> dict[str, Any]:
    """What the page must show, read from the same database it serves."""
    con = sqlite3.connect(db_path)
    try:
        cards = int(con.execute("SELECT count(*) FROM cards").fetchone()[0])
        card_id = int(con.execute("SELECT min(id) FROM cards").fetchone()[0])
        product_id = int(con.execute("SELECT min(id) FROM products").fetchone()[0])
        data_version = str(con.execute("SELECT data_version FROM schema_meta").fetchone()[0])
        name = str(
            con.execute(
                "SELECT name_jp FROM cards WHERE length(name_jp) >= 2 ORDER BY id LIMIT 1"
            ).fetchone()[0]
        )
        legal = {
            fmt: int(
                con.execute(
                    "SELECT count(*) FROM card_format_legality WHERE format_code = ? AND legal = 1",
                    (fmt,),
                ).fetchone()[0]
            )
            for fmt in ("standard", "eternal")
        }
        restricted = int(
            con.execute(
                "SELECT count(*) FROM card_format_legality WHERE format_code = 'eternal'"
                " AND (legal = 0 OR (max_copies IS NOT NULL AND max_copies != 3))"
            ).fetchone()[0]
        )
        banned_id, limited_id, limited_max = con.execute(
            "SELECT (SELECT card_id FROM card_format_legality WHERE format_code = 'eternal'"
            " AND legal = 0 ORDER BY card_id LIMIT 1),"
            " (SELECT card_id FROM card_format_legality WHERE format_code = 'eternal'"
            " AND legal = 1 AND max_copies IS NOT NULL AND max_copies != 3"
            " ORDER BY card_id LIMIT 1),"
            " (SELECT max_copies FROM card_format_legality WHERE format_code = 'eternal'"
            " AND legal = 1 AND max_copies IS NOT NULL AND max_copies != 3"
            " ORDER BY card_id LIMIT 1)"
        ).fetchone()
        standard_id = int(
            con.execute(
                "SELECT min(card_id) FROM card_format_legality"
                " WHERE format_code = 'standard' AND legal = 1"
            ).fetchone()[0]
        )
    finally:
        con.close()
    return {
        "legal": legal,
        "restricted": restricted,
        "banned_id": banned_id,
        "limited_id": limited_id,
        "limited_max": limited_max,
        "standard_id": standard_id,
        "cards": cards,
        "card_id": card_id,
        "product_id": product_id,
        "data_version": data_version,
        "query": name[:2],
    }


def count_shown(page: Any) -> int:
    text: str = page.locator("#count strong").inner_text()
    match = re.match(r"([\d,]+)\s", text)
    if match is None:
        raise SmokeFailure(f"unreadable result count: {text!r}")
    return int(match.group(1).replace(",", ""))


def wait_count(page: Any, predicate: Callable[[int], bool], what: str) -> int:
    page.wait_for_selector("#count strong", timeout=TIMEOUT_MS)
    last = -1
    for _ in range(100):
        last = count_shown(page)
        if predicate(last):
            return last
        page.wait_for_timeout(100)
    raise SmokeFailure(f"result count never {what}, last seen {last}")


def check_detail_view(page: Any, base: str, route: str, problems: list[str]) -> None:
    view = "#view-set" if route.startswith("/set/") else "#view-detail"
    page.goto(f"{base}#{route}")
    page.wait_for_selector(f"{view}:not([hidden])", timeout=TIMEOUT_MS)
    expect(page.locator(view).inner_text().strip() != "", f"{route}: view is empty")
    expect(not page.locator("#state.is-error").is_visible(), f"{route}: error state shown")
    expect(not problems, f"{route}: console problems: {problems}")


def check_legality(page: Any, base: str, expected: dict[str, Any], total: int) -> None:
    """The format filter (counts, hash, reload) and the badges on the detail view."""
    page.goto(f"{base}#/")
    page.wait_for_selector("#view-browse:not([hidden])", timeout=TIMEOUT_MS)
    wait_count(page, lambda n: n == total, "the full count")
    for key, want in (
        ("standard", expected["legal"]["standard"]),
        ("eternal", expected["legal"]["eternal"]),
        ("restricted", expected["restricted"]),
    ):
        page.select_option("#f-format", key)
        got = wait_count(page, partial(operator.eq, int(want)), f"{want} for format {key}")
        expect(got == want, f"format {key}: {got} shown, database has {want}")
        expect(f"format={key}" in page.url, f"format filter not in the hash: {page.url}")
    page.reload()
    page.wait_for_selector("#view-browse:not([hidden])", timeout=TIMEOUT_MS)
    wait_count(page, lambda n: n == expected["restricted"], "the restricted count after reload")
    expect(page.locator("#f-format").input_value() == "restricted", "format filter lost on reload")
    expect(
        page.locator(".row .lg-banned").count() > 0 or page.locator(".row .lg-limit").count() > 0,
        "no banned or limited badge on the table rows",
    )
    page.goto(f"{base}#/")
    page.wait_for_selector("#view-browse:not([hidden])", timeout=TIMEOUT_MS)

    cases = (
        (expected["banned_id"], ".lg-banned", "Banned"),
        (expected["limited_id"], ".lg-limit", f"Limited {expected['limited_max']}"),
        (expected["standard_id"], ".lg-std", "Standard"),
    )
    for card_id, selector, text in cases:
        page.goto(f"{base}#/card/{card_id}")
        page.wait_for_selector("#view-detail:not([hidden]) .legality", timeout=TIMEOUT_MS)
        badge = page.locator(f"#view-detail .legality {selector}")
        expect(badge.count() == 1, f"card {card_id}: no {text!r} badge")
        expect(badge.inner_text() == text, f"card {card_id}: badge reads {badge.inner_text()!r}")
        if selector != ".lg-std":
            note = page.locator("#view-detail .lg-note").inner_text()
            expect("regulation as of" in note, f"card {card_id}: no source and date note: {note!r}")


def run(base: str, expected: dict[str, Any], executable_path: str | None) -> None:
    problems: list[str] = []

    def on_console(msg: Any) -> None:
        if msg.type in ("error", "warning"):
            problems.append(f"console {msg.type}: {msg.text}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable_path)
        page = browser.new_page()
        page.on("console", on_console)
        page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))

        page.goto(base)
        page.wait_for_selector("#view-browse:not([hidden])", timeout=TIMEOUT_MS)
        expect(not page.locator("#state.is-error").is_visible(), "the page shows an error state")

        chip = page.locator("#db-chip").inner_text()
        expect(
            chip.startswith(f"DB {expected['data_version']}"),
            f"header shows {chip!r}, expected DB {expected['data_version']}",
        )
        total = wait_count(page, lambda n: n > 0, "positive")
        expect(total == expected["cards"], f"{total} cards shown, database has {expected['cards']}")

        page.fill("#search", expected["query"])
        narrowed = wait_count(page, lambda n: n < total, "narrowed by the search")
        expect(narrowed > 0, f"search {expected['query']!r} found nothing")
        page.fill("#search", "")
        wait_count(page, lambda n: n == total, "restored")

        # A filter and a hash reload keep the state.
        page.select_option("#f-cost", "0")
        filtered = wait_count(page, lambda n: n < total, "narrowed by the cost filter")
        expect("cost=0" in page.url, f"cost filter not in the hash: {page.url}")
        page.reload()
        page.wait_for_selector("#view-browse:not([hidden])", timeout=TIMEOUT_MS)
        wait_count(page, lambda n: n == filtered, "equal to the filtered count after reload")
        expect(page.locator("#f-cost").input_value() == "0", "cost filter lost on reload")
        page.goto(f"{base}#/")
        page.reload()
        wait_count(page, lambda n: n == total, "restored")

        # The grid toggles.
        page.click("#view-grid")
        page.wait_for_selector(".tile", timeout=TIMEOUT_MS)
        expect("view=grid" in page.url, f"grid not in the hash: {page.url}")
        expect(page.locator("#view-grid").get_attribute("aria-pressed") == "true", "grid not on")
        page.click("#view-table")
        page.wait_for_selector(".row", timeout=TIMEOUT_MS)
        expect(page.locator("#view-table").get_attribute("aria-pressed") == "true", "table not on")

        expect(
            ATTRIBUTION_SNIPPET in page.locator("#attribution").inner_text(),
            "attribution text missing from the footer",
        )

        check_legality(page, base, expected, total)
        check_detail_view(page, base, f"/card/{expected['card_id']}", problems)
        check_detail_view(page, base, f"/set/{expected['product_id']}", problems)

        expect(not problems, "console problems: " + "; ".join(problems))
        browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="URL the page is served at, e.g. http://127.0.0.1:8000/")
    parser.add_argument("--db", type=Path, required=True, help="the fixture database being served")
    parser.add_argument("--executable-path", help="Chromium or chrome-headless-shell binary")
    args = parser.parse_args()
    base = args.base_url if args.base_url.endswith("/") else args.base_url + "/"
    try:
        run(base, read_expected(args.db), args.executable_path)
    except SmokeFailure as err:
        print(f"SMOKE FAILED: {err}", file=sys.stderr)
        return 1
    except Exception as err:  # browser or navigation failure: still a failure
        print(f"SMOKE ERROR: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
