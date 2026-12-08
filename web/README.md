# BS Database: the static site

The static front end for the built database ([ADR 0013](../docs/adr/0013-static-review-browser.md), [ADR 0018](../docs/adr/0018-site-is-product-front-end.md)). It is plain HTML, CSS and ES modules with a vendored [sql.js](vendor/sql.js/VERSION.md): no npm, no build step, no backend. Architecture and measurements: [docs/architecture/web.md](../docs/architecture/web.md).

The site shows deck legality (Standard, Eternal, banned, limited) and has a format filter; see [Legality](../docs/architecture/web.md#legality).

## Run it locally

You need a database built with schema 1.1.x (`bsdb build`), gzipped next to the page:

```bash
mkdir -p web/db
gzip -kc data/battle_spirits.db > web/db/battle_spirits.db.gz
uv run python -m http.server -d web 8000
# open http://localhost:8000/
```

For the small fixture database instead:

```bash
BSDB_NORMALIZED_DIR=tests/goldens/normalized uv run bsdb build --out build/fixtures.db --built-at 2026-01-01T00:00:00Z
gzip -kc build/fixtures.db > web/db/battle_spirits.db.gz
```

`web/db/*.db*` is git-ignored: never commit a database or an image.

## Smoke test

`tests/web/smoke.py` (not run by pytest) loads the page in headless Chromium against the fixture database and exits non-zero on failure. CI runs it in `.github/workflows/pages.yml`. Locally, with the fixture database gzipped in `web/db/` as above:

```bash
uv run python -m http.server -d web 8000 &
uv run --with playwright==1.65.3 playwright install chromium
uv run --with playwright==1.65.3 python -I tests/web/smoke.py http://127.0.0.1:8000/ --db build/fixtures.db
```

The deck store and the deck TOML module have their own script, run the same way against the same server (no database needed):

```bash
uv run --with playwright==1.65.3 python -I tests/web/deck_smoke.py http://127.0.0.1:8000/
```

The deckbuilder views (create, add from browse, tiles and detail, counts, format, reload, import, export) are covered by `tests/web/deckbuilder_smoke.py` against the fixture database; `--shots <dir>` also writes screenshots:

```bash
uv run --with playwright==1.65.3 python -I tests/web/deckbuilder_smoke.py http://127.0.0.1:8000/
```

The validator in the page must give the same result as `bsdb deck validate`. `tests/web/deck_parity.py` compares them on every fixture deck (it serves its own temporary copy of `web/`, and needs the project installed, so run it with `uv run`):

```bash
uv run --with playwright==1.65.3 python -I tests/web/deck_parity.py
```

If a browser is already installed, add `--executable-path <chromium or chrome-headless-shell>`. Playwright is not a project dependency: it is added per run by `uv run --with`.

## Files

| Path | Role |
| --- | --- |
| `index.html`, `css/app.css` | Page shell (`noindex`, CSP meta tag), styles, light and dark tokens |
| `js/config.js` | Database URL, expected schema, image kill switch, repository URL, attribution text |
| `js/app.js` | Entry point: load, progress, error states, start |
| `js/db.js`, `js/search.js`, `js/data.js` | Fetch and open the database, search text, catalog |
| `js/filters.js`, `js/browse.js`, `js/virtual.js`, `js/images.js` | Browse state and URL hash, table and grid, windowing, thumbnails |
| `js/router.js` | Hash router with a view registry |
| `js/detail.js`, `js/detail-data.js`, `js/report.js` | Card detail view, its queries, the report dialog |
| `js/setview.js` | Set view (`#/set/<product_id>`): number order, gaps, duplicates |
| `js/shortcuts.js`, `js/theme.js`, `js/theme-init.js` | Keyboard shortcuts, theme |
| `js/deckstore.js` | Deck store in `localStorage` (`bsdb.decks.v1`): list, create, rename, duplicate, delete, format, counts, active deck (no DOM) |
| `js/decktoml.js`, `js/deckio.js` | Deck file (the CLI TOML subset): `parseDeckToml`, `serializeDeckToml`, `DeckTomlError`; download and file-input helpers |
| `js/deckapp.js`, `js/dialogs.js` | Deckbuilder plumbing: the shared store, number index, "add to the active deck", header selector; modal dialogs and toasts |
| `js/decklist.js`, `js/deckedit.js` | Deck list (`#/decks`) and deck editor (`#/deck/<id>`) views |
| `js/deckcheck.js`, `js/deckcheckview.js` | Deck validation with CLI parity (`checkDeck`, no DOM) and the legality panel and list tag |
| `vendor/sql.js/` | sql.js 1.17.0 with its checksums |

## Image kill switch

Set `IMAGES_ENABLED = false` in `js/config.js` to stop every image request. The thumbnail toggle is then disabled and ignored.
