"""Headless smoke test of the deckbuilder views (``web/``, issue #251).

A plain script, not a pytest module: it needs a browser and a running server.

    python -I tests/web/deckbuilder_smoke.py http://127.0.0.1:8000/ [--executable-path PATH]
                                                                    [--shots DIR]

Needs ``playwright`` (``uv run --with playwright==<pin>``) and the fixture database next to
the page, see ``web/README.md``. ``--shots`` also writes screenshots of the deck views.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import expect as pw_expect

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "decks"
TIMEOUT_MS = 30_000
GOAL = 40

STATE_JS = "() => JSON.parse(localStorage.getItem('bsdb.decks.v1') || 'null')"
OVERFLOW_JS = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
SERIALIZE_JS = """
async (deck) => {
  const { serializeDeckToml } = await import('/js/decktoml.js');
  return serializeDeckToml(deck);
}
"""


class DeckbuilderFailure(Exception):
    """A deckbuilder smoke check failed."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise DeckbuilderFailure(message)


def state(page: Page) -> dict[str, Any]:
    got = page.evaluate(STATE_JS)
    expect(got is not None, "no deck state in localStorage")
    return dict(got)


def total(deck: dict[str, Any]) -> int:
    return int(sum(deck["cards"].values()))


def run(base: str, executable_path: str | None, shots: Path | None) -> None:
    problems: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable_path)
        ctx = browser.new_context(viewport={"width": 1280, "height": 1500}, accept_downloads=True)
        page = ctx.new_page()
        page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
        page.goto(base)
        page.wait_for_selector(".row .add-btn", timeout=TIMEOUT_MS)

        # --- no deck yet: the first + offers to create one
        page.locator(".row .add-btn").first.click()
        page.wait_for_selector("dialog[open] input[name=name]")
        page.fill("dialog[open] input[name=name]", "Smoke deck")
        page.select_option("dialog[open] select[name=format]", "standard")
        page.click("dialog[open] button.primary")
        page.wait_for_selector("#toast:not([hidden])")
        expect("Smoke deck (1)" in page.inner_text("#toast"), f"toast: {page.inner_text('#toast')}")
        st = state(page)
        expect(len(st["decks"]) == 1 and st["active"] == st["decks"][0]["id"], f"state: {st}")
        deck_id = st["decks"][0]["id"]
        expect(page.locator("#active-deck-select").count() == 1, "no active deck selector")

        # --- add from the browse rows until the deck has GOAL cards
        n_rows = page.locator(".row .add-btn").count()
        expect(n_rows >= 14, f"too few rows rendered: {n_rows}")
        added = 1
        for i in range(n_rows):
            for _ in range(3):
                if added >= GOAL:
                    break
                page.locator(".row .add-btn").nth(i).click()
                added += 1
        deck = state(page)["decks"][0]
        expect(total(deck) == GOAL, f"browse adds: {total(deck)} != {GOAL}")

        # --- grid tiles
        page.click("#view-grid")
        page.wait_for_selector(".tile > .add-btn")
        page.locator(".tile > .add-btn").first.click()
        expect(total(state(page)["decks"][0]) == GOAL + 1, "tile add did not add a copy")
        page.click("#view-table")

        # --- flip cards: either face adds that face's number, with the hint in the tooltip
        page.fill("#search", "BS52-TX01")
        pw_expect(page.locator(".row")).to_have_count(2, timeout=TIMEOUT_MS)
        btn = page.locator(".row .add-btn").first
        expect("flip card" in (btn.get_attribute("title") or ""), "no flip hint in the tooltip")
        number = btn.get_attribute("data-add-number") or ""
        expect(number.startswith("BS52-TX01("), f"flip number: {number}")
        btn.click()
        expect(state(page)["decks"][0]["cards"].get(number) == 1, "flip face number not added")
        page.fill("#search", "")

        # --- card detail
        page.locator(".row .c-name a").first.click()
        page.wait_for_selector("#detail-add")
        before = total(state(page)["decks"][0])
        page.click("#detail-add")
        expect(total(state(page)["decks"][0]) == before + 1, "detail add did not add a copy")
        page.goto(f"{base}#/")
        page.wait_for_selector(".row")

        # --- deck list
        page.click("#nav-decks")
        page.wait_for_selector(".deck-item")
        item = page.locator(".deck-item").first
        expect("Smoke deck" in item.inner_text() and "Active" in item.inner_text(), "deck item")
        expect(f"{total(state(page)['decks'][0])} cards" in item.inner_text(), "deck item count")
        if shots:
            page.screenshot(path=str(shots / "decks-list-desktop.png"), full_page=True)

        # --- editor: counts, keyboard, remove, format
        item.locator("a.deck-name").click()
        page.wait_for_selector(".deck-row")
        expect(page.locator("#deck-check").count() == 1, "legality panel missing")
        state_now = page.get_attribute("#deck-check", "data-state")
        expect(state_now in ("legal", "illegal"), f"legality panel state: {state_now}")
        expect(
            (state_now == "illegal") == (page.locator("#deck-check .violation").count() > 0),
            "violations list does not match the legality state",
        )
        expect(page.locator(".deck-group").count() >= 2, "cards not grouped by type")
        first = page.locator(".deck-row").first
        num = first.get_attribute("data-number") or ""
        c0 = state(page)["decks"][0]["cards"][num]
        first.locator('[data-act="inc"]').focus()
        page.keyboard.press("Enter")
        expect(state(page)["decks"][0]["cards"][num] == c0 + 1, "keyboard + did not add")
        expect(page.evaluate("document.activeElement.dataset.act") == "inc", "focus lost after +")
        page.locator(f'[data-number="{num}"][data-act="dec"]').click()
        page.locator(f'[data-number="{num}"][data-act="dec"]').click()
        left = state(page)["decks"][0]["cards"].get(num, 0)
        expect(left == c0 - 1, "− did not remove a copy")
        page.locator(f'[data-number="{num}"][data-act="rm"]').click()
        expect(num not in state(page)["decks"][0]["cards"], "× did not remove the card")
        page.click('.seg button[data-format="eternal"]')
        expect(state(page)["decks"][0]["format"] == "eternal", "format switch")
        page.fill(".deck-title", "Smoke renamed")
        page.press(".deck-title", "Enter")
        expect(state(page)["decks"][0]["name"] == "Smoke renamed", "rename in the editor")
        want = total(state(page)["decks"][0])
        expect(f"{want} cards" in page.inner_text(".deck-total"), "total in the header")
        if shots:
            page.screenshot(path=str(shots / "deck-editor-desktop.png"), full_page=True)

        # --- reload keeps the deck, the format and the active deck
        page.reload()
        page.wait_for_selector(".deck-row", timeout=TIMEOUT_MS)
        expect(page.input_value(".deck-title") == "Smoke renamed", "name lost on reload")
        pressed = page.locator('#view-deck .seg button[aria-pressed="true"]')
        expect(pressed.get_attribute("data-format") == "eternal", "format lost")
        expect(f"{want} cards" in page.inner_text(".deck-total"), "total lost on reload")
        expect(page.input_value("#active-deck-select") == deck_id, "active deck lost on reload")

        # --- export compares with the stored deck
        with page.expect_download() as dl:
            page.click("#deck-export")
        exported = Path(dl.value.path()).read_text("utf-8")
        deck = state(page)["decks"][0]
        expected = page.evaluate(SERIALIZE_JS, deck)
        expect(exported == expected, f"export differs:\n{exported}\n---\n{expected}")
        expect(dl.value.suggested_filename == "Smoke renamed.toml", dl.value.suggested_filename)

        # --- import: a good file (unknown numbers are listed separately), a bad one (line shown)
        page.click("#nav-decks")
        page.wait_for_selector(".deck-item")
        page.set_input_files("#deck-import", str(FIXTURES / "legal_standard.toml"))
        pw_expect(page.locator(".deck-item")).to_have_count(2)
        page.set_input_files("#deck-import", str(FIXTURES / "zero_count.toml"))
        page.wait_for_selector(".deck-msg:not([hidden])")
        msg = page.inner_text(".deck-msg")
        expect(re.search(r"zero_count\.toml: line \d+", msg) is not None, msg)
        expect(len(state(page)["decks"]) == 2, "a bad file created a deck")
        page.locator(".deck-item", has_text="legal_standard").locator("a.deck-name").click()
        page.wait_for_selector(".deck-unknown")
        unknown = page.inner_text(".deck-unknown").lower()
        expect("not in this database" in unknown, "unknown numbers not listed")

        # --- rename, duplicate, set active, delete (confirm) on the list
        page.click("#nav-decks")
        page.wait_for_selector(".deck-item")
        orig_id = next(d["id"] for d in state(page)["decks"] if d["name"] == "legal_standard")
        card = page.locator(f'.deck-item[data-deck-id="{orig_id}"]')
        card.get_by_role("button", name=re.compile("^Duplicate")).click()
        pw_expect(page.locator(".deck-item")).to_have_count(3)
        card.get_by_role("button", name=re.compile("^Rename")).click()
        page.fill("dialog[open] input[name=name]", "Imported")
        page.click("dialog[open] button.primary")
        page.wait_for_selector(".deck-item >> text=Imported")
        imported = page.locator(".deck-item", has_text="Imported")
        imported.get_by_role("button", name=re.compile("^Set active")).click()
        expect(state(page)["active"] == imported.get_attribute("data-deck-id"), "set active")
        imported.get_by_role("button", name=re.compile("^Delete")).click()
        page.click("dialog[open] button:has-text('Cancel')")
        expect(len(state(page)["decks"]) == 3, "cancelled delete removed a deck")
        imported.get_by_role("button", name=re.compile("^Delete")).click()
        page.click("dialog[open] button.primary")
        pw_expect(page.locator(".deck-item")).to_have_count(2)
        expect(len(state(page)["decks"]) == 2, "delete")

        # --- an unknown deck id
        page.goto(f"{base}#/deck/does-not-exist")
        page.wait_for_selector(".deck-missing:not([hidden])")

        # --- mobile layout: no sideways scroll, controls reachable
        page.set_viewport_size({"width": 390, "height": 800})
        page.goto(f"{base}#/decks")
        page.wait_for_selector(".deck-item")
        if shots:
            page.screenshot(path=str(shots / "decks-list-mobile.png"), full_page=True)
        page.goto(f"{base}#/deck/{deck_id}")
        page.wait_for_selector(".deck-row")
        over = page.evaluate(OVERFLOW_JS)
        expect(over <= 1, f"editor scrolls sideways on mobile by {over}px")
        if shots:
            page.screenshot(path=str(shots / "deck-editor-mobile.png"), full_page=True)
        page.goto(f"{base}#/")
        page.wait_for_selector(".row .add-btn")
        expect(page.locator(".row .add-btn").first.is_visible(), "+ not visible on mobile")
        over = page.evaluate(OVERFLOW_JS)
        expect(over <= 1, f"browse scrolls sideways on mobile by {over}px")
        browser.close()

    expect(not problems, f"page problems: {problems}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="served site, e.g. http://127.0.0.1:8000/")
    parser.add_argument("--executable-path", default=None)
    parser.add_argument("--shots", type=Path, default=None, help="write screenshots here")
    args = parser.parse_args()
    base = args.base if args.base.endswith("/") else args.base + "/"
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    try:
        run(base, args.executable_path, args.shots)
    except DeckbuilderFailure as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print("deckbuilder smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
