"""Headless smoke test of the deck store and the deck TOML module (``web/``, issue #250).

A plain script, not a pytest module: it needs a browser and a running server.

    python -I tests/web/deck_smoke.py http://127.0.0.1:8000/ [--executable-path PATH]

Needs ``playwright`` (``uv run --with playwright==<pin>``), see ``web/README.md``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "decks"
# Fixtures the parser itself rejects (the rest only fail the legality rules).
PARSE_INVALID = {"bad_format.toml", "zero_count.toml", "no_cards.toml"}

MALFORMED = {
    "not toml": "this is not toml\n",
    "float count": 'format = "standard"\n[cards]\n"F-01" = 1.5\n',
    "zero count": 'format = "standard"\n[cards]\n"F-01" = 0\n',
    "negative count": 'format = "standard"\n[cards]\n"F-01" = -2\n',
    "string count": 'format = "standard"\n[cards]\n"F-01" = "3"\n',
    "unknown format": 'format = "legacy"\n[cards]\n"F-01" = 1\n',
    "missing format": '[cards]\n"F-01" = 1\n',
    "duplicate key": 'format = "standard"\n[cards]\n"F-01" = 1\n"F-01" = 2\n',
    "duplicate format": 'format = "standard"\nformat = "eternal"\n[cards]\n',
    "unknown table": 'format = "standard"\n[extra]\n',
    "unknown key": 'format = "standard"\nname = "x"\n[cards]\n',
    "no cards table": 'format = "eternal"\n',
}

STORE_JS = """
async () => {
  const { createDeckStore, STORAGE_KEY, CORRUPT_KEY } = await import('/js/deckstore.js');
  const mem = new Map();
  const fake = {
    getItem: (k) => (mem.has(k) ? mem.get(k) : null),
    setItem: (k, v) => mem.set(k, String(v)),
    removeItem: (k) => mem.delete(k),
  };
  const out = {};
  const s = createDeckStore(fake);
  out.empty = s.listDecks().length === 0 && s.getActive() === null;
  const a = s.createDeck('A', 'standard');
  out.active = s.getActive().id === a.id;
  s.setCount(a.id, 'F-01', 3);
  s.addCard(a.id, 'F-01', 1);
  s.addCard(a.id, 'F-02', 2);
  out.counts = JSON.stringify(s.getDeck(a.id).cards);
  s.addCard(a.id, 'F-02', -5);
  s.setCount(a.id, 'F-01', 0);
  out.removed = JSON.stringify(s.getDeck(a.id).cards);
  s.setCount(a.id, 'F-03', 2);
  s.setFormat(a.id, 'eternal');
  s.renameDeck(a.id, 'Renamed');
  const b = s.duplicateDeck(a.id);
  s.setCount(b.id, 'F-03', 1);
  out.dup = [s.getDeck(a.id).cards['F-03'], s.getDeck(b.id).cards['F-03'], b.format, b.id !== a.id];
  out.saved = JSON.parse(mem.get(STORAGE_KEY)).decks.length;
  s.setActive(b.id);
  s.deleteDeck(b.id);
  out.afterDelete = [s.listDecks().length, s.getActive() && s.getActive().name];
  let err = null;
  try { s.setFormat(a.id, 'legacy'); } catch (e) { err = e.message; }
  out.badFormat = err !== null;
  out.reload = createDeckStore(fake).getDeck(a.id).name;
  mem.set(STORAGE_KEY, '{not json');
  const c = createDeckStore(fake);
  out.corrupt = [c.listDecks().length, mem.get(CORRUPT_KEY)];
  return out;
}
"""

TOML_JS = """
async ([valid, malformed]) => {
  const { parseDeckToml, serializeDeckToml, DeckTomlError } = await import('/js/decktoml.js');
  const bad = [];
  for (const [name, text] of Object.entries(valid)) {
    const first = parseDeckToml(text);
    const second = parseDeckToml(serializeDeckToml({ name, ...first }));
    const norm = (d) => JSON.stringify([d.format, Object.entries(d.cards).sort()]);
    if (norm(first) !== norm(second)) bad.push(`roundtrip ${name}`);
  }
  const errors = {};
  for (const [name, text] of Object.entries(malformed)) {
    try {
      parseDeckToml(text);
      errors[name] = null;
    } catch (e) {
      errors[name] = e instanceof DeckTomlError ? e.message : `wrong error: ${e}`;
    }
  }
  const lineErr = (() => {
    const t = 'format = "standard"\\n[cards]\\n"F-01" = 0\\n';
    try { parseDeckToml(t); } catch (e) { return e.line; }
  })();
  const sample = serializeDeckToml({ name: 'N', format: 'eternal', cards: { 'B-2': 1, 'A-1': 3 } });
  return { bad, errors, lineErr, sample };
}
"""

PERSIST_SET_JS = """
async () => {
  localStorage.clear();
  const { createDeckStore } = await import('/js/deckstore.js');
  const s = createDeckStore();
  const d = s.createDeck('Persisted', 'eternal');
  s.addCard(d.id, 'F-01', 2);
  return d.id;
}
"""

PERSIST_GET_JS = """
async (id) => {
  const { createDeckStore } = await import('/js/deckstore.js');
  const d = createDeckStore().getDeck(id);
  return d && [d.name, d.format, d.cards['F-01']];
}
"""


class DeckSmokeFailure(Exception):
    """A deck smoke check failed."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise DeckSmokeFailure(message)


def run(base: str, executable_path: str | None) -> None:
    valid = {p.name: p.read_text("utf-8") for p in sorted(FIXTURES.glob("*.toml"))}
    for name in PARSE_INVALID:
        valid.pop(name)
    expect(len(valid) >= 5, f"too few valid fixture decks: {sorted(valid)}")
    problems: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable_path)
        page = browser.new_page()
        page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
        # Any page of the served site gives the origin for imports and localStorage.
        page.goto(f"{base}css/app.css")

        res: dict[str, Any] = page.evaluate(TOML_JS, [valid, MALFORMED])
        expect(not res["bad"], f"round trip failed: {res['bad']}")
        for name, message in res["errors"].items():
            expect(
                isinstance(message, str) and not message.startswith("wrong error"),
                f"malformed {name!r} not rejected with DeckTomlError: {message}",
            )
        expect(res["lineErr"] == 3, f"error line {res['lineErr']}, expected 3")
        expect(
            res["sample"] == '# N\nformat = "eternal"\n\n[cards]\n"A-1" = 3\n"B-2" = 1\n',
            f"unexpected serialization: {res['sample']!r}",
        )

        out: dict[str, Any] = page.evaluate(STORE_JS)
        expect(out["empty"] and out["active"], f"store start: {out}")
        expect(out["counts"] == '{"F-01":4,"F-02":2}', f"counts: {out['counts']}")
        expect(out["removed"] == "{}", f"removal: {out['removed']}")
        expect(out["dup"] == [2, 1, "eternal", True], f"duplicate: {out['dup']}")
        expect(out["saved"] == 2, f"saved decks: {out['saved']}")
        expect(out["afterDelete"] == [1, "Renamed"], f"delete: {out['afterDelete']}")
        expect(out["badFormat"], "setFormat accepted an unknown format")
        expect(out["reload"] == "Renamed", "a new store lost the decks")
        expect(out["corrupt"] == [0, "{not json"], f"corrupt storage: {out['corrupt']}")

        deck_id = page.evaluate(PERSIST_SET_JS)
        page.reload()
        got = page.evaluate(PERSIST_GET_JS, deck_id)
        expect(got == ["Persisted", "eternal", 2], f"deck lost on reload: {got}")
        browser.close()

    expect(not problems, f"page problems: {problems}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="served site, e.g. http://127.0.0.1:8000/")
    parser.add_argument("--executable-path", default=None)
    args = parser.parse_args()
    base = args.base if args.base.endswith("/") else args.base + "/"
    try:
        run(base, args.executable_path)
    except DeckSmokeFailure as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print("deck smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
