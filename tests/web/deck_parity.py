"""Parity of the page's deck validator with ``bsdb deck validate`` (``web/``, issue #252).

A plain script, not a pytest module: it needs a browser. It serves a temporary copy of ``web/``
with the tiny deck database of ``tests/deck_support.py`` as ``db/battle_spirits.db.gz`` (nothing in
``web/`` is touched), runs every fixture deck through the CLI and through ``web/js/deckcheck.js``,
and compares the legal flag, the total, and the violation codes, numbers and messages.

    python -I tests/web/deck_parity.py [--executable-path PATH]

Needs ``playwright`` (``uv run --with playwright==<pin>``) and the project installed, see
``web/README.md``.
"""

from __future__ import annotations

import argparse
import functools
import gzip
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
WEB = ROOT / "web"
FIXTURES = ROOT / "tests" / "fixtures" / "decks"
CLI = "from bs_database.cli import app; app()"

PAGE_JS = """
async ([name, text]) => {
  const { parseDeckToml } = await import('/js/decktoml.js');
  const { loadDatabase } = await import('/js/db.js');
  const { checkDeck } = await import('/js/deckcheck.js');
  globalThis.__parity ??= await loadDatabase(() => {});
  let deck;
  try { deck = parseDeckToml(text); } catch (e) { return { parseError: e.message }; }
  return checkDeck(globalThis.__parity.db, deck);
}
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def build_db(path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tests"))
    from deck_support import build_deck_db

    conn = build_deck_db(path)
    conn.execute(
        "INSERT INTO schema_meta (id, schema_version, data_version, built_at, generator)"
        " VALUES (1, '1.1.0', 'parity', '2026-01-01T00:00:00Z', 'deck_parity')"
    )
    conn.commit()
    conn.close()


def cli_result(db: Path, deck: Path, out: Path) -> tuple[int, dict[str, Any] | None]:
    out.unlink(missing_ok=True)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            CLI,
            "deck",
            "validate",
            str(deck),
            "--db",
            str(db),
            "--json",
            str(out),
        ],
        capture_output=True,
        text=True,
    )
    report = json.loads(out.read_text("utf-8")) if out.exists() else None
    return proc.returncode, report


def run(executable_path: str | None) -> int:
    with tempfile.TemporaryDirectory(prefix="deck-parity-") as tmp_name:
        tmp = Path(tmp_name)
        site = tmp / "web"
        shutil.copytree(WEB, site, ignore=shutil.ignore_patterns("db"))
        (site / "db").mkdir()
        db = tmp / "deck.db"
        build_db(db)
        (site / "db" / "battle_spirits.db.gz").write_bytes(gzip.compress(db.read_bytes()))

        handler = functools.partial(QuietHandler, directory=str(site))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}/"

        table: list[tuple[str, str, str, str]] = []
        failures: list[str] = []
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=executable_path)
                page = browser.new_page()
                # index.html loads sql.js; its own boot may fail on the tiny database (unused)
                page.goto(base)
                for path in sorted(FIXTURES.glob("*.toml")):
                    text = path.read_text("utf-8")
                    web: dict[str, Any] = page.evaluate(PAGE_JS, [path.name, text])
                    code, cli = cli_result(db, path, tmp / "r.json")
                    if "parseError" in web:
                        # The CLI must also reject the file (exit 2, no report).
                        ok = code == 2 and cli is None
                        table.append(
                            (path.name, "(rejected)", "(rejected)", "ok" if ok else "DIFF")
                        )
                        if not ok:
                            failures.append(
                                f"{path.name}: page rejects ({web['parseError']}), CLI exit {code}"
                            )
                        continue
                    if cli is None:
                        failures.append(f"{path.name}: the page parses it, the CLI exit {code}")
                        table.append(
                            (
                                path.name,
                                "(rejected)",
                                ",".join(v["code"] for v in web["violations"]),
                                "DIFF",
                            )
                        )
                        continue
                    cli_codes = [v["code"] for v in cli["violations"]]
                    web_codes = [v["code"] for v in web["violations"]]
                    same = (
                        cli_codes == web_codes
                        and cli["legal"] == web["legal"]
                        and cli["total"] == web["total"]
                        and cli["format"] == web["format"]
                        and cli["violations"] == web["violations"]
                        and (code == 0) == web["legal"]
                    )
                    table.append(
                        (
                            path.name,
                            ",".join(cli_codes) or "legal",
                            ",".join(web_codes) or "legal",
                            "ok" if same else "DIFF",
                        )
                    )
                    if not same:
                        failures.append(f"{path.name}: CLI {cli} != page {web}")
                browser.close()
        finally:
            server.shutdown()

    width = max(len(r[0]) for r in table)
    print(f"{'deck'.ljust(width)}  {'cli codes'.ljust(40)} {'page codes'.ljust(40)} parity")
    for name, cli_text, web_text, status in table:
        print(f"{name.ljust(width)}  {cli_text.ljust(40)} {web_text.ljust(40)} {status}")
    if len(table) < 10:
        failures.append(f"too few fixture decks compared: {len(table)}")
    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print(f"deck parity passed ({len(table)} decks)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable-path", default=None)
    args = parser.parse_args()
    return run(args.executable_path)


if __name__ == "__main__":
    sys.exit(main())
