# The site (`web/`)

BS Database (the site) is a static page that lets collaborators browse the built database, filter it and spot wrong values, bad translations, missing images and gaps. Decision: [ADR 0013](../adr/0013-static-review-browser.md). Issue: [#185](https://github.com/AleFire99/BS_Database/issues/185) (epic [#148](https://github.com/AleFire99/BS_Database/issues/148)). Design tokens and components: [design/corecheck.md](../design/corecheck.md).

> **Product front end.** ADR 0013 called the page a throw-away review browser and #227 removed it. The owner restored it on 2026-12-08 ([#246](https://github.com/AleFire99/BS_Database/issues/246), [#247](https://github.com/AleFire99/BS_Database/issues/247)): [ADR 0018](../adr/0018-site-is-product-front-end.md) supersedes ADR 0013 decision 9, and the site is part of the final product. It serves the released database.

## Principles

- Plain HTML, CSS and ES modules. No npm, no bundler, no backend.
- sql.js 1.17.0 is vendored in `web/vendor/sql.js/` with its source and checksums ([VERSION.md](../../web/vendor/sql.js/VERSION.md)).
- Every view carries the attribution text of [policy.md §4](../sources/policy.md#4-redistribution-and-attribution), the fan-project notice, a takedown link and the build date. The page is `noindex`.
- No image file is stored anywhere. Thumbnails are hotlinked from batspi.com on demand, behind an opt-in and a kill switch (`IMAGES_ENABLED` in `web/js/config.js`).
- The page refuses a database whose `schema_version` is not in the `EXPECTED_SCHEMA` series (1.1, that is 1.1.x).

## Flow

```mermaid
flowchart LR
    build["bsdb release make<br/>(owner's machine)"] --> pre["release asset<br/>battle_spirits.db"]
    pre --> pages["GitHub Pages<br/>web/ + db/battle_spirits.db.gz<br/>(#188)"]
    pages --> browser["Browser"]
    browser --> sqljs["sql.js<br/>in-memory database"]
    sqljs --> text["search_text table<br/>one text per card"]
    sqljs --> catalog["Catalog in JS<br/>one object per card"]
    text --> views["Views<br/>table, grid, card, set"]
    catalog --> views
```

## Page load

```mermaid
sequenceDiagram
    actor User
    participant App as app.js
    participant DB as db.js
    participant Host as Pages / http.server
    participant SQL as sql.js
    participant Search as search.js and data.js
    participant Router as router.js

    User->>App: open the page
    App->>DB: loadDatabase(progress)
    DB->>Host: GET db/battle_spirits.db.gz
    Host-->>DB: bytes (progress bar)
    DB->>DB: gunzip with DecompressionStream
    DB->>SQL: new Database(bytes)
    DB->>SQL: SELECT from schema_meta
    alt schema_version is not 1.1.x
        DB-->>App: LoadError(schema)
        App-->>User: error state
    else matches
        DB-->>App: db, meta, timings
        App->>Search: buildSearchIndex, loadCatalog
        App->>Router: initBrowse, start
        Router-->>User: table or grid from the URL hash
    end
```

## Files

| Path | Role |
| --- | --- |
| `web/index.html`, `web/css/app.css` | Shell, tokens, layout, mobile rules |
| `web/js/config.js` | `DB_URL`, `EXPECTED_SCHEMA`, `IMAGES_ENABLED`, repository URL, attribution |
| `web/js/db.js` | Fetch with progress, gunzip, open, `schema_meta` check, error kinds |
| `web/js/search.js` | `search_text` table and the `LIKE` query |
| `web/js/data.js` | One-time catalog queries into plain objects |
| `web/js/filters.js` | Filter and sort state, URL hash parse and serialise, filtering |
| `web/js/virtual.js`, `web/js/browse.js`, `web/js/images.js` | Windowed list, browse view, thumbnails |
| `web/js/router.js` | View registry (`register`, `getView`, `browseHash`) |
| `web/js/detail.js`, `web/js/detail-data.js`, `web/js/report.js` | Card detail view (#186): queries, rendering, report dialog and link builder |
| `web/js/setview.js` | Set view (#187): number order, gaps and duplicates |
| `web/js/shortcuts.js`, `web/js/theme.js` | Shortcuts and help dialog, theme |
| `web/js/deckapp.js`, `web/js/dialogs.js`, `web/js/decklist.js`, `web/js/deckedit.js` | Deckbuilder (#251): shared store and add-to-deck, dialogs and toast, deck list, deck editor |

### Extension points for #186 and #187

A view is `{el, show(route, ctx), hide()}` registered with `register(name, view)` from `router.js`. `detail.js` registers `"card"` (`#/card/<card_id>`, #186), `setview.js` registers `"set"` (`#/set/<product_id>`, #187), `decklist.js` registers `"decks"` (`#/decks`) and `deckedit.js` registers `"deck"` (`#/deck/<deck_id>`, a string id). `ctx` is `{db, meta, catalog}`. `browseHash()` returns the browse URL with its filters, for a back link. `#header-extra` in `index.html` is a slot for the report button.

## URL hash

The browse state is in the hash, so a link reproduces the view: `#/?q=phoenix&color=red,blue&cost=5&type=spirit&set=12&family=40&review=findings,noen&view=grid&sort=cost&dir=desc`. Defaults are omitted. Typing in the search replaces the history entry; filter changes push one.

## Queries

All SQL runs once at load, except the search and the thumbnail lookup.

| Purpose | Tables |
| --- | --- |
| Lookups for the filters | `card_types`, `colors`, `products` (English name, falls back to the code), `families` |
| One object per card | `cards` with `translation_statuses` and `translation_sources` (English name status and source) |
| Numbers | `card_numbers`: the first number is shown, the count after it as `+n` (ADR 0004: a card can have several numbers) |
| Colours, families | `card_colors`, `card_families` |
| Products | `printings` joined to `card_numbers`: every product a card is printed in (set filter), the earliest one is shown |
| Findings | `findings` joined to `quality_rules`: count and worst severity per card |
| Effects | `card_effects`: any `machine` status, any blank `text_en` |
| Images | `printing_images` through `printings` and `card_numbers`: cards with at least one image |
| Thumbnail (on demand) | `printing_images` with `image_sizes.code = 'small'`, first by `position` |

Review filters:

- **Has findings**: the card has a row in `findings` (`card_id`).
- **Machine-translated**: the name status is `machine`, or any effect status is `machine`.
- **Missing image**: no `printing_images` row on any printing.
- **Missing English**: blank `name_en`, or any effect with a blank `text_en`.

All filters combine with AND and with the search. Colour is the exception inside its own group: several selected colours match any of them. Filtering and sorting run on the in-memory catalog, not in SQL.

## Legality

`data.js` reads legality once at load (`loadLegality`): the view `card_format_legality` pivoted per card (`legal.standard`, `legal.eternal`, `maxCopies`) and `card_regulations` joined on `cards.deck_name_key` for the source (`type_mark` wins over `card_text`) and the latest `as_of`. A card's `mark` is `banned` (not Eternal-legal), `limited` (a max other than the format default of 3), `unlimited` (NULL) or none. The format filter (`format=standard|eternal|restricted`, "Banned or limited", in the hash) tests these fields in memory. Badges (`legalityBadges` in `dom.js`) are on table rows (a Legality column; the second line of a mobile row), grid tiles and the card detail, where a note gives the copy limit, the source (official list mark or card text) and "regulation as of <date>". See [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md).

## Card detail

`#/card/<id>` opens `detail.js`. On screens of 1100px and wider it is a 720px panel at the right and the list stays visible and keeps the card highlighted (`j` and `k` move to the next card, `Esc` closes). Below that it takes the page, with a "Results" back link.

Queries (`detail-data.js`, one card, on demand, so the catalog stays free of Japanese text):

| Group | Tables |
| --- | --- |
| Identity | `cards`, `card_types`, `card_numbers` (all numbers), `printings` with `products`, `variants`, `rarities` (all printings of every number, ADR 0004) |
| Other face | `card_faces` (#125, ADR 0014): each number of a flip card shows "Other face: <number> <name>", a link to the card of the paired number |
| Gameplay | `card_colors`, `card_symbols`, `card_reductions`, `card_levels`, `brave_details`, `ultimate_details`, `card_credits` |
| Effects | `card_effects` by `position` with `effect_kinds`, `card_effect_levels`, `card_effect_keywords` |
| Families, flavor | `card_families` with `families`; `cards.flavor_text_*` with its own status and source (ADR 0012) |
| Provenance | `card_source_pages` with `source_pages` and `sources`: batspi URL, `fetched_at`, parser version |
| Findings | `findings` joined to `quality_rules` on `card_id`, grouped by severity |
| Images | `printing_images` with `image_sizes`: `large`, else `small` |

Rules:

- **Badges** use the real codes: status `pending`, `machine`, `reviewed`, `failed` and source `batspi`, `official`, `fandom`, `manual`, `machine`. A blank `text_en` shows "Translation pending".
- **Show original** reveals every Japanese text (names, effects, timings, flavor, conditions, printing details). Japanese stays in the DOM but hidden by CSS; the switch is remembered in `localStorage` (`corecheck.original`).
- **Image**: the selected printing's image is hotlinked (`referrerpolicy="no-referrer"`, `loading="lazy"`, alt text), only on this view, with a printing selector when there are several. With `IMAGES_ENABLED = false`, no image, or a load error, a placeholder and a link to the image or the batspi page are shown. The CSP `img-src` already allows `https://batspi.com`.

### Report a problem

The dialog (field, current value, what is wrong, expected value, optional finding) builds a link to the `data-error` form with the field ids of CONTRIBUTING.md. The page never posts anything: the visitor submits the issue on GitHub. The link is an anchor with `target="_blank"` and `rel="noopener noreferrer"`, updated on every input. `what` starts with the field and its current value and ends with the database version; `url` is the review link to the card. Values are cut, and `what` is shortened further, until the whole link is under 7,600 characters. Each finding row has a "Report" button that pre-fills `finding`.

```mermaid
sequenceDiagram
    actor User
    participant Page as detail.js
    participant Dialog as report.js
    participant GH as GitHub issue form
    User->>Page: Report a problem (header, card, or a finding row)
    Page->>Dialog: openReport(card, fields, finding?)
    Dialog-->>User: field, current value, what is wrong, expected
    User->>Dialog: edits the form
    Dialog->>Dialog: buildReportUrl(), truncate under 7600 characters
    Dialog-->>User: "Continue to GitHub" link updated
    User->>GH: opens the link in a new tab (noopener)
    GH-->>User: data-error form pre-filled
    User->>GH: submits the issue
```

## Set view

Route `#/set/<product_id>`, module `web/js/setview.js` (#187). It lists one product's card numbers in order and marks the gaps and the duplicates. Entry points: the Set cell of the browse table, the "Open set view" link that appears next to the Set filter once a set is selected, and the product cells of the card detail's printings table. The view links back to `#/?set=<id>` and its card rows to `#/card/<id>`.

The header shows the product code (or "No product code"), the English name (the Japanese one only if there is no English name), the product type and the release date. Tiles: numbers present, gaps, duplicates, cards with findings. The toggle "Only gaps, duplicates and findings" hides the plain rows with CSS only. The legend explains the gap, duplicate and expected-skip styles.

Queries, both per opened set, with the product id as parameter:

```sql
-- one row per printing of the product
SELECT n.number, n.card_id, r.code AS rarity, v.code AS variant
FROM printings p
JOIN card_numbers n ON n.id = p.card_number_id
JOIN variants v ON v.id = p.variant_id
LEFT JOIN rarities r ON r.id = p.rarity_id
WHERE p.product_id = ?;

-- findings of the cards of the product, for the Check column
SELECT f.card_id, f.rule_id, q.severity, q.title
FROM findings f JOIN quality_rules q ON q.id = f.rule_id
WHERE f.card_id IN (SELECT n.card_id FROM printings p
                    JOIN card_numbers n ON n.id = p.card_number_id
                    WHERE p.product_id = ?);
```

Name, colour, type and cost come from the in-memory catalog. One row per number: a number printed in several variants is one row with its rarities joined.

### Gap rule

1. Parse each number as `prefix`, numeric run and suffix, the prefix being everything before the last numeric run (`BS42-`, `BS42-X`, `26RBS02-CP`). A number without digits is not analysed.
2. Gaps are only computed for a product of type `booster`, `starter` or `collab` that has a code, and only for prefixes that start with that code (`BS42-…` in `BS42`). Reprint packs (`BSC…`), promos, magazines and other products mix numbers of other sets, so the numbers of other sets are listed under their own prefix with "gaps not checked".
3. Inside such a prefix, the missing numbers between the minimum and the maximum numeric part are listed. A number counts as present with any suffix: `BS52-007(A)` and `(B)` (the two faces of a flip card) make number 7 present. The zero padding of the present numbers is kept for the missing ones (`SD03-004`).
4. The **main series** (`BS42-`, `SD03-`) gives **gap rows**: one "Not in database · missing between A and B" row per missing number, counted in the Gaps tile. A and B are the nearest present numbers.
5. A scheme that legitimately skips numbers (`X`, `XX`, `CP`, `RV`, `AX`, `CX`, `TX`, `TCP`, `10thX`, any other letters after the set code, [batspi.md §5](../sources/batspi.md#5-card-numbers)) gives one muted **expected skip** row per run of missing numbers. It is not counted as a gap, and the toggle hides it.

The gap rows only say that the database has no card for that number. They cannot tell a missing source entry from a number that was never printed (batspi.md §4: `第一弾` has no entry for `BS01-002`).

### Duplicate rule

`card_numbers.number` is unique in the schema, so the same number can never belong to two cards, and a number never occurs twice in a set. What can occur is **a number with more than one printing in the product** (`printings` is unique on number, product and variant, so the variants differ). That is what the view flags as "Duplicate number · 2 printings (normal, secret)" and counts in the Duplicates tile. In the full database it happens only for `BS74-CX01` to `CX03` (normal and secret). The view also shows, muted and not counted, "also BS01-X01" when the same card has several numbers inside the product (ADR 0004, 68 such cards in the database).

### Tested sets

Checked with a headless browser against the full database, in the light and dark themes and at 390 px, without console errors.

| Set | Product id | What it shows |
| --- | --- | --- |
| `BS03` Part Three: The Battle | 16 | Known gaps: main series `BS03-002` to `BS03-149`, 119 present, 29 missing |
| `SD03` Horse God Dan Deck | 234 | Small set with known gaps: `SD03-004`, `005`, `008`, `013` |
| `26RBS02` Flying wind of illusion | 2 | X and CP schemes: `26RBS02-X04` to `X17` has 2 present, the 12 missing are muted expected skips and are not counted |
| `BS41`, `BS38` | 54, 51 | Complete main series plus X, XX, CP and RV: no gaps |
| `BS52` Rebirth Chapter 1 | 65 | The 12 flip numbers (A/B) are not gaps |
| `BS74` Contract Part: Ring Chapter 3 | 87 | 3 duplicates: `BS74-CX01` to `CX03`, normal and secret |
| A product without code | 303, 448 | Set column and header use the English name; no gap check |

## Search

sql.js 1.17.0 is compiled with FTS3 only, so there is no FTS5 and no trigram tokenizer (ADR 0013, decision 5, amended). The page builds one table after load:

```sql
CREATE TABLE search_text AS
SELECT c.id AS card_id,
       c.name_jp || ' ' || ifnull(c.name_en, '') || ' ' || <all numbers> || ' ' || <all effects jp and en> AS txt
FROM cards c;
```

A query is split on spaces, and every word must appear (`txt LIKE '%word%' ESCAPE '\'`, words ANDed). `LIKE` ignores ASCII case, and Japanese matches as typed. There is no minimum length. A search runs on every keystroke.

If the data grows or `LIKE` becomes slow, the fallback is an optional `bsdb build --fts` output, which needs its own decision.

## Deck store

Decks live only in the browser (#250), in `localStorage` under `bsdb.decks.v1`, managed by `web/js/deckstore.js` (no DOM; the storage object is injectable for tests):

```json
{"version": 1, "decks": [{"id": "uuid", "name": "…", "format": "standard", "cards": {"F-01": 3}, "created": "ISO", "updated": "ISO"}], "active": "uuid"}
```

Unreadable or invalid JSON is copied to `bsdb.decks.v1.corrupt` and the store starts empty. A setCount of 0 removes the card.

Import and export use the CLI deck file ([deck.md](deck.md)) through `web/js/decktoml.js`: `#` comments, `format = "standard"|"eternal"` and a `[cards]` table of `"number" = count` (quoted or bare keys, positive integers). Duplicates, unknown tables or keys, bad counts and unknown formats raise `DeckTomlError` with the line number. Export writes a `# name` comment, `format` and the cards sorted by number; `web/js/deckio.js` has the download and file-input helpers. Checked by `tests/web/deck_smoke.py`.

## Deckbuilder

The deck views (#251, epic [#246](https://github.com/AleFire99/BS_Database/issues/246)) sit on the deck store above and the catalog. `#/decks` lists the decks in the BSS_app DeckItem layout (name, format, card count, colour counts, average cost, type counts, updated) with new, import `.toml`, rename, duplicate, export, set active and delete (after a confirmation). `#/deck/<id>` is the editor: an editable name, a Standard or Eternal switch, the total, and the cards grouped by type then sorted by cost and number. Each row shows the number, the English name (Japanese when there is none), cost, colours, the legality badges of ADR 0017 and a count with − and + buttons and a remove button. Numbers that are not in the database are listed apart with a warning and stay in the deck and the export. The panel `#deck-check` shows the validation result (next section) and is re-rendered on every `deckeditor:render` event.

`+` buttons on the browse rows, the grid tiles and the card detail add one copy to the **active deck** and show a toast ("Added N to Deck (n)"). With no deck, the button first asks for a name and a format. The header has a "Decks" link and the active-deck selector with an "Open" link. A flip card is one physical card: adding either face adds that face's number once (the tooltip says so); the faces share one deck-name key when copies are counted ([deck.md](deck.md)). Everything is stored by `deckstore.js`, so a reload keeps the decks and the active deck.

```mermaid
flowchart LR
    browse["Browse rows and tiles<br/>(+ button)"] --> app["deckapp.js<br/>addToActive, number index"]
    detail["Card detail<br/>(+ Add to deck)"] --> app
    app --> store["deckstore.js<br/>localStorage bsdb.decks.v1"]
    list["#/decks<br/>decklist.js"] --> store
    edit["#/deck/id<br/>deckedit.js"] --> store
    list --> io["deckio.js, decktoml.js<br/>import and export .toml"]
    edit --> io
    store -. "decks-changed" .-> header["Header<br/>active-deck selector"]
    catalog["Catalog (data.js)<br/>names, cost, legality"] --> edit
    catalog --> list
    edit --> check["#deck-check<br/>deckcheckview.js, deckcheck.js"]
```

Checked by `tests/web/deckbuilder_smoke.py`.

## Deck validation

`web/js/deckcheck.js` (#252) runs the rules of the CLI validator ([deck.md](deck.md), `src/bs_database/deck/validate.py`) over the same SQL: `checkDeck(db, deck)` takes the sql.js handle and `{format, cards}` and returns `{format, total, legal, violations: [{code, message, numbers}]}`. It is pure (no DOM) and reads `deck_rules`, `formats` and the view `card_format_legality`. The codes, their order and the messages are those of the CLI: `unknown_number`, `too_few_cards`, `too_many_cards` (only when the format has a maximum), `banned`, `not_in_format` (Standard only), `too_many_copies` (per `deck_name_key`, the smallest `max_copies` of the key; a flip pair listed by both faces counts twice), `contract_kinds` (Eternal: more than one kind of 契約 card). A database without the view or without rules for the format raises `DeckCheckError` and the panel says it cannot check.

`web/js/deckcheckview.js` listens to `deckeditor:render` and fills `#deck-check`: "Legal for <Format>" (`data-state="legal"`), or the list of violations with the code, the message and the card numbers with their names (`data-state="illegal"`). `#/decks` shows a Legal or Not legal tag on each deck.

```mermaid
sequenceDiagram
    actor User
    participant Edit as deckedit.js
    participant View as deckcheckview.js
    participant Check as deckcheck.js
    participant SQL as sql.js (card_format_legality, deck_rules)

    User->>Edit: add, remove or change format
    Edit->>Edit: store update, renderCards
    Edit-->>View: deckeditor:render {deck, check}
    View->>Check: checkDeck(db, deck)
    loop each card number
        Check->>SQL: card, class, legal, max_copies for the format
        SQL-->>Check: row or none (unknown_number)
    end
    Check-->>View: {legal, total, violations}
    View-->>User: Legal for Standard, or the violations by code
```

`tests/web/deck_parity.py` proves the two validators agree: it builds the tiny deck database of `tests/deck_support.py`, serves a temporary copy of `web/` with it, and for every `tests/fixtures/decks/*.toml` compares `bsdb deck validate --json` with `checkDeck` (legal flag, total, codes, numbers and messages; files the CLI rejects must be rejected by `parseDeckToml` too). It runs in the web-smoke job.

## Measured timings

Full database (`data/battle_spirits.db`: 39.2 MB, 11.8 MB gzipped, 14,693 cards, 7,186 findings), headless Chromium 1243 on a laptop, served by `python -m http.server` on localhost. The download is a loopback copy, so it says nothing about a real network.

| Step | Time |
| --- | --- |
| Download (loopback) | about 50 ms |
| Gunzip (`DecompressionStream`) | about 135 ms |
| Open in sql.js, read `schema_meta` | about 50 ms |
| Build `search_text` | about 150 ms (137 ms in Node 22) |
| Load the catalog (8 queries) | about 235 ms |
| One search, any term | 10 to 19 ms (`phoenix` 57 hits, a Japanese substring 43 hits, `draw` 2,817 hits) |
| Search plus filter and redraw | about 18 ms |

After the bytes arrive, the page is usable in about 0.6 s. On a real connection the 11.8 MB download dominates. The table renders about 18 rows and the grid about 42 tiles at a time, whatever the result count. The page prints its own timings in the footer.

## Run locally

See [web/README.md](../../web/README.md).

```bash
gzip -kc data/battle_spirits.db > web/db/battle_spirits.db.gz
uv run python -m http.server -d web 8000
```

## CI and hosting

[`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) runs a headless smoke test and deploys the page to GitHub Pages ([#188](https://github.com/AleFire99/BS_Database/issues/188)). The full database is not in git: the deploy job downloads `battle_spirits.db` and `SHA256SUMS` from the release named in `DB_RELEASE` (v1.1.0), checks the checksum and the schema and gzips it.

```mermaid
flowchart TD
    PR["pull request touching web/"] --> Smoke
    Push["push to dev or main, or manual run with deploy"] --> Smoke
    Smoke["web-smoke: build the fixture database,<br/>serve web/, run tests/web/smoke.py"] -->|pull request| Done["end: no deploy"]
    Smoke -->|push or deploy| Download["download release DB_RELEASE:<br/>battle_spirits.db and SHA256SUMS"]
    Download --> Verify["verify sha256, schema_version in EXPECTED_SCHEMA series,<br/>gzip"]
    Verify --> Assemble["_site = web/ + db/battle_spirits.db.gz<br/>+ robots.txt, no image files"]
    Assemble --> Deploy["deploy-pages (environment github-pages)"]
```

The smoke test (`tests/web/smoke.py`, Playwright, not collected by pytest) loads the page against the 46-card fixture database and checks: no console error or CSP violation, the version chip, the result count, search, a filter that survives a reload, the table and grid toggle, the `#/card/<id>` and `#/set/<id>` views and the attribution footer. It does not look inside the detail views.

The site is `https://alefire99.github.io/BS_Database/`. It is `noindex` and `robots.txt` disallows everything.

### Refresh the database

Publish the release with `bsdb release make` and `/wf-release`, bump `DB_RELEASE` in `pages.yml` and merge, or run `gh workflow run pages.yml --ref dev -f deploy=true`. The deploy job refuses a database whose checksum is not in `SHA256SUMS` or whose `schema_version` is not in the page's `EXPECTED_SCHEMA` series.

### Takedown

Per [ADR 0013](../adr/0013-static-review-browser.md), decision 8: point `DB_RELEASE` at a release without the content and re-run the workflow with `deploy=true`, or disable Pages in the repository settings. The site is gone from Pages as soon as it is disabled.

## Known limits

- The automated test is a smoke test only (see above); it does not check the content of the detail views.
- The set shown for a card is its earliest product by release date, as its code or, for the 722 products without one, its name. Cards without printings show a dash.
