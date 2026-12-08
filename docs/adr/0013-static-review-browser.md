# 0013. Static review browser on GitHub Pages

- Status: Deprecated. The review site, `web/` and the Pages workflow were removed after v1.0.0 (owner, 2026-12-08, [#227](https://github.com/AleFire99/BS_Database/issues/227)); consumers use the release assets ([consumers.md](../consumers.md)).
- Date: 2026-12-06

## Context

Collaborators need to review the built database to find wrong values, bad translations, missing images and gaps in sets. Today the full build exists only on the owner's machine: 14,693 cards, 24,108 printings and 34,977 effects in the #161 run, about 31 MB as measured in #148. CI builds only the golden fixtures, because `data/normalized` is not in the repository ([build.md](../architecture/build.md)). The final product is an Android app, like the sister project BSS_app. The review page is a tool for this phase, not the product.

The existing pieces constrain the design in four ways:

- **Findings.** The build report keeps at most 3 free-text examples per quality rule (`MAX_EXAMPLES`, `build/quality/model.py`). It cannot show every finding on a card.
- **Search.** FTS is not in `schema.sql`. [ADR 0005](0005-text-first-effects-and-translations.md) leaves search as a later build option. The stock sql.js 1.17.0 is compiled with FTS3 only: it has no FTS5 and no trigram tokenizer, so `CREATE VIRTUAL TABLE ... USING fts5` fails with `no such module: fts5`.
- **Redistribution.** [ADR 0006](0006-scraping-and-redistribution-policy.md) allows the redistribution of card data and text, with attribution, an unofficial fan-project notice and a takedown route. It never allows images or raw HTML. It is silent on showing batspi images by hotlinking them, and one of its drivers is low load on the source sites.
- **Schema.** Changes are not migrated ([ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md)), so a reader must check the schema version.

Epic [#148](https://github.com/AleFire99/BS_Database/issues/148) asked the owner to decide the open points. The owner answered at Gate A on 2026-12-05 ([analysis](https://github.com/AleFire99/BS_Database/issues/148#issuecomment-7443889468)).

## Decision drivers

- Reviewers install nothing and need no account other than GitHub to report an error.
- No backend to run or pay for.
- Stay inside ADR 0006: attribution on display, no image or raw HTML hosted, low load on batspi.
- Little JavaScript to maintain in a Python repository.
- One source of truth for the quality rules (`build/quality/rules.py`).
- Easy to remove when the Android app replaces it.

## Options considered

1. **Hosting**
   - A static page on GitHub Pages that loads the `.db` with sql.js: free, with no server. The whole DB is downloaded once.
   - A small backend such as Datasette: smaller first load, but a server to host, secure and pay for.
   - A downloadable DB and a desktop SQLite viewer: no hosting, but every reviewer must install a tool, and errors cannot be reported from inside it.
2. **Tooling**
   - Plain HTML/CSS/JS with a vendored sql.js: nothing to install or update, but no bundler comforts.
   - npm and Vite: modern tooling, but a JS toolchain and a lockfile to keep up in a Python repository.
3. **Findings on a card**
   - `bsdb build` writes a findings table: the page only reads, and every consumer gets the table.
   - The page runs the rule SQL in sql.js: no schema change, but the rule text is copied into the page, and some rules need `PRAGMA foreign_key_check`.
   - The 3 report examples only: no work, but an approximate panel.
4. **Images**
   - Hotlink everywhere: the best review experience, but the most requests to batspi (a grid of 14k cards).
   - Hotlink on the detail view only: one image at a time.
   - Link-out only: no request from the page, but the image cannot be checked in place.
5. **Source of the full DB**
   - A pre-release asset that the owner uploads: works now.
   - The DB committed to a `gh-pages` branch: binary history in git.
   - Wait for the release asset of [#14](https://github.com/AleFire99/BS_Database/issues/14): blocks the epic until v1.0.0.
6. **Search index**
   - LIKE on an in-memory aggregated text, built in the browser at load: works with the stock sql.js, no artefact change, no index to build beyond one table.
   - An FTS5 trigram index built in the browser at load: it needs a sql.js build with FTS5, which means a custom build or another library (both against the plain-vendored-sql.js driver).
   - `bsdb build --fts`: a fast page and a bigger artefact for every consumer.

## Decision

1. **Static page.** The review browser is a static, client-only page in `web/`, written in plain HTML, CSS and JavaScript. It uses a vendored sql.js, with its version pinned and its checksum recorded next to it. There is no npm, no build toolchain and no backend.
2. **Hosting.** The page is hosted on public GitHub Pages with `<meta name="robots" content="noindex">`. Every view shows:
   - the attribution text of [policy.md §4](../sources/policy.md#4-redistribution-and-attribution);
   - the unofficial fan-project notice;
   - a takedown link to the repository issues;
   - the build date of the database.

   The page is labelled as a review tool.
3. **Database.** The Pages workflow downloads the full database from a pre-release asset that the owner uploads. CI never builds the full database. When the release asset of #14 exists, it replaces the pre-release.
4. **Findings.** `bsdb build` writes every quality-rule finding with its entity kind and id to a `findings` table ([#184](https://github.com/AleFire99/BS_Database/issues/184), schema 0.3.0). The page only reads that table and never runs rule SQL. The report stays as it is.
5. **Search.** The page searches names, card numbers and effect text, in Japanese and English, with `LIKE` over an in-memory table that holds one aggregated text per card. It is built in the browser after load and the artefact does not change. The stock sql.js 1.17.0 has no FTS5, so a trigram index is not available (amended 2026-12-05, [#185](https://github.com/AleFire99/BS_Database/issues/185)). Measured on the full database (14,693 cards):
   - building the text table: 137 ms in Node, 146 ms in headless Chromium;
   - one query: 10 to 15 ms in Node, 10 to 19 ms in Chromium, whatever the term (a Japanese substring, a common word with 2,817 hits).

   A substring of any length matches, with no minimum. If the data grows or `LIKE` becomes slow, the fallback is an optional `bsdb build --fts` output, which needs its own decision (an amendment to this ADR or a new ADR).
6. **Images.**
   - The page hotlinks images from `printing_images.source_url` on the card detail view only, one card at a time, with `referrerpolicy="no-referrer"` and `loading="lazy"`.
   - The grid shows placeholders, with an opt-in toggle for thumbnails.
   - A kill switch (one constant in the page configuration) turns every image into a plain link to batspi.
   - No image file is stored in the repository, the Pages artefact or the database.

   In the project's view, hotlinking is not redistribution by the project, because the visitor's browser fetches the image from batspi. It is limited by the low-load driver of ADR 0006.
7. **Schema pin.** The page reads `schema_meta` and refuses a `schema_version` that it was not written for, with a clear error.
8. **Takedown.** A takedown request handled under [policy.md §4](../sources/policy.md#4-redistribution-and-attribution) also covers the site. The content is removed from the database, the pre-release asset is replaced, and Pages is redeployed. If the fix cannot ship quickly, the Pages site is disabled until it does. A request about images turns the kill switch on.
9. **Throw-away scope.** The page is not the product and gets no features beyond review: no deckbuilding, no semantic search, no accounts and no editing. The owner removes it (`web/`, the Pages workflow and the Pages site) when either of these happens:
   - the Android app covers the review use;
   - the page is not used for one full release cycle.

This is the project's position, not legal advice.

## Consequences

### Positive

- Reviewers open a URL and report each error as a pre-filled issue from the `data-error` template ([#183](https://github.com/AleFire99/BS_Database/issues/183)).
- The findings table makes the quality rules available to every consumer of the database, not only the page.
- The site hosts only data that ADR 0006 already allows in a release, with no image and no raw HTML, though ahead of the first release.

### Negative and costs

- The whole database becomes a public, easily copied mirror, ahead of the first release. The copyright risk accepted in ADR 0006 applies, and the takedown must also purge Pages.
- The first load is about 31 MB (Pages compresses it). Building the in-browser search text takes about 150 ms ([#185](https://github.com/AleFire99/BS_Database/issues/185), measured).
- The Python CI does not test JavaScript. [#188](https://github.com/AleFire99/BS_Database/issues/188) adds a smoke test against the fixture database.
- batspi may block hotlinks, or ask the project to stop. The kill switch handles both.
- The page must follow every schema version bump.

### Follow-up

- The sub-issues of #148: [#183](https://github.com/AleFire99/BS_Database/issues/183), [#184](https://github.com/AleFire99/BS_Database/issues/184), [#185](https://github.com/AleFire99/BS_Database/issues/185), [#186](https://github.com/AleFire99/BS_Database/issues/186), [#187](https://github.com/AleFire99/BS_Database/issues/187) and [#188](https://github.com/AleFire99/BS_Database/issues/188).
- #14: the release asset replaces the pre-release.
- ADR 0006 follow-up: the attribution column in `schema_meta`. The page does not depend on it.

## Links

- Epic: [#148](https://github.com/AleFire99/BS_Database/issues/148); issue: [#182](https://github.com/AleFire99/BS_Database/issues/182)
- [ADR 0004](0004-card-printing-identity.md), [ADR 0005](0005-text-first-effects-and-translations.md), [ADR 0006](0006-scraping-and-redistribution-policy.md), [ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md), [ADR 0012](0012-english-text-term-protection-and-provenance.md)
- [policy.md](../sources/policy.md), [batspi.md §7](../sources/batspi.md#7-images)
