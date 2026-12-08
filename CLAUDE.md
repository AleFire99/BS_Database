# CLAUDE.md

Guidance for Claude Code in this repository.

## Workflow (mandatory)

This repo opts into the owner's global workflow (`.github/workflow.yml`), so **load the `wf-workflow` skill first** before planning, coding, committing or touching GitHub. In short:

- Work only from an issue.
- Two human gates: 🛑 A (epic plan) and 🛑 D (merge to `dev`/`main`). In between, run the sub-issues on your own up to merged PRs, and ask only real decisions.
- The chat is the Opus orchestrator and delegates to the `wf-*` haiku/sonnet subagents.
- Branches: `feature/<epic#>-…` and `task/<sub#>-…`. Never commit to `main` or `dev`.
- Milestones are release targets (`vX.Y.Z`); an epic and its sub-issues share one.
- Use Conventional Commits with a `Refs #n` footer.
- Python is **uv only**.

Full human-readable version: [CONTRIBUTING.md](CONTRIBUTING.md). Board: GitHub Project #3 "BS Database".

## Project goal

A complete, normalized database of the **Japanese Battle Spirits** TCG (sets, cards, families, cores, effects, images), distributed as a versioned release artefact. The sister project [BSS_app](https://github.com/AleFire99/BSS_app) does the same for Battle Spirits Saga, with a SQLite schema, a Telegram bot and a mobile app, and is the reference for conventions.

Current state: the legacy scripts were restructured into the `bs_database` package with the `bsdb` CLI (epic #7), behaviour-preserving. Data model (#8) and sources (#9) are done and the scraper rewrite (#10) is implemented (`bsdb scrape`); the normalize package (#93) replaces the legacy normalizer (`bsdb normalize`); the glossaries were curated from the full scrape in #96 (`bsdb glossary review`, product-code prefix rule); `schema.sql` is the database schema (#119) and `bsdb build` loads `data/normalized` into it (#120, SQLAlchemy and the legacy loader removed) and checks it with quality rules and a build report (#122); epic #147 (English effect text) is complete: protected machine translation of effect, flavor and condition texts ([ADR 0012](docs/adr/0012-english-text-term-protection-and-provenance.md)), normalized schema 1.4.0, `schema.sql` 0.2.0, build rules Q024/Q041/Q042, measured in [docs/translation/quality-v0.6.0.md](docs/translation/quality-v0.6.0.md); epic #148 (review browser, `web/`) shipped in v0.6.0, was removed in #227 and restored in #247 as the product front end ([ADR 0018](docs/adr/0018-site-is-product-front-end.md), epic #246); v1.0.0 adds flip faces (#125), printing block icons (#131), level-range header fixes (#133), checked image links without local images (epic #13, [ADR 0015](docs/adr/0015-image-links-checked-by-sample-no-local-images.md)) and verifiable releases (epic #14: schema 1.0.0, `notices`, `bsdb release`, GPL-3.0-or-later, consumer guide [docs/consumers.md](docs/consumers.md), [ADR 0016](docs/adr/0016-release-versioning-and-licensing.md)); epic #229 (deck rules and legality) adds the official rules ([docs/rules/deck-construction.md](docs/rules/deck-construction.md)), [ADR 0017](docs/adr/0017-deck-regulation-and-format-legality.md), schema 1.1.0 (`formats`, `deck_rules`, `card_regulations`, view `card_format_legality`) and `bsdb deck validate`; the site is a deckbuilder with in-browser validation (epic #246, released in v1.2.0, [docs/architecture/web.md](docs/architecture/web.md)); next: v1.3.0 (#126, #132, #142, #224) and further deckbuilding features; see [docs/architecture/overview.md](docs/architecture/overview.md) for known issues.

## Commands

```bash
uv sync                                  # install env from uv.lock
uv run ruff check && uv run ruff format --check
uv run mypy
uv run pytest
uv run pre-commit run --all-files
.github/scripts/check-mermaid.sh         # render-check all mermaid blocks (needs Chrome)
```

## Layout

| Path | Role |
| --- | --- |
| `src/bs_database/cli.py` | Typer app, entry point `bsdb` (`scrape`, `normalize`, `build [--out] [--built-at] [--strict] [--image-check]`, `glossary review`, `glossary fandom`, `images check [--db] [--sample] [--size] [--prefix] [--seed] [--out] [--dry-run]`, `release make vX.Y.Z [--out] [--built-at] [--force] [--strict]`, `release verify <dir> [--tag]`, `deck validate FILE [--db] [--json]`) |
| `src/bs_database/settings.py`, `log.py` | `BSDB_*` settings and logging setup |
| `src/bs_database/ingest/`, `parsers/` | Scraper (epic #10): `ingest.policy`/`http`/`cache` (polite fetching), `ingest.state` (resume), `ingest.pipeline`/`report`/`parsed_store` (`bsdb scrape`; `--retry-failed`, `--offline` and `--reparse` rebuild the parsed tree from the cache with no request, parsed schema 2.1.0, [ADR 0010](docs/adr/0010-parsed-schema-type-marks-levels-symbols-credits.md)), `parsers/` (pure HTML parsers); see [docs/architecture/scraper.md](docs/architecture/scraper.md) |
| `src/bs_database/glossary.py`, `data/glossary/*.csv` | Glossary loader/validator and the 13 curated CSVs (JP to code and English; the closed `timings` and `card_classes` kinds have 117 and 2 rows, `keywords` 348); see [CONTRIBUTING.md](CONTRIBUTING.md#adding-a-glossary-entry) |
| `src/bs_database/normalize/`, `glossary.py` | `bsdb normalize` (#93): `records`, `rules`, `pipeline`, `translation`, `protection`, `report` (#95: machine-translated names, `--strict`, `_report.json`; #159: protected machine translation of effect, flavor and condition texts, schema 1.4.0, `--strict` fails above 2% failed texts) map `data/parsed` to `data/normalized` through `data/glossary/*.csv`; see [docs/architecture/normalization.md](docs/architecture/normalization.md) |
| `src/bs_database/translate/` | Translator (#94): `Translator` protocol, `NullTranslator`, `QuickMTTranslator` (#102, offline, optional `mt` group), SQLite `TranslationCache`, `CachedTranslator`, `make_translator`; term protection (#156, #166, #167, [ADR 0012](docs/adr/0012-english-text-term-protection-and-provenance.md)): `protect`, `protected` (`ProtectedTranslator`, engine `quickmt-ja-en+prot3`), `factory.protected()`; quality record [docs/translation/quality-v0.6.0.md](docs/translation/quality-v0.6.0.md); see [docs/architecture/translation.md](docs/architecture/translation.md) |
| `src/bs_database/review/`, `ingest/fandom.py`, `parsers/fandom.py` | `bsdb glossary review --legacy-db <v0.1.0 db> [--out] [--fandom]` (#96) and `bsdb glossary fandom` (#104): corpus, legacy join, fandom `api.php` names (client, parser, `fandom_names.json`, only feeding the review per [ADR 0009](docs/adr/0009-fandom-api-glossary-names.md)), proposals; writes `review.md` and ready-to-copy CSVs to `data/review/`; see [CONTRIBUTING.md](CONTRIBUTING.md#curating-with-the-review-command) |
| `src/bs_database/release.py` | `bsdb release make\|verify` (#216, [ADR 0016](docs/adr/0016-release-versioning-and-licensing.md)): build (errors fail; warnings go to the report reviewed at Gate D) with `data_version=<tag>`, stamp and notice checks, `SHA256SUMS`, `release-notes-extra.md`; output in git-ignored `dist/release`; see [docs/architecture/release.md](docs/architecture/release.md) |
| `src/bs_database/deck/` | `bsdb deck validate` (#234, [ADR 0017](docs/adr/0017-deck-regulation-and-format-legality.md)): `model`, `loader` (TOML deck file: `format`, `[cards]` number to count), `validate` (counts per `deck_name_key` against `card_format_legality`; codes `unknown_number`, `too_few_cards`, `banned`, `not_in_format`, `too_many_copies`, `contract_kinds`); exit 0 legal, 1 violations, 2 file or DB errors; see [docs/architecture/deck.md](docs/architecture/deck.md) |
| `src/bs_database/images/` | `bsdb images check` (#208, [ADR 0015](docs/adr/0015-image-links-checked-by-sample-no-local-images.md)): `sample` (stratified by `card/<dir>`), `check` (runner, atomic `check.json`); HEAD through `HttpClient.check`, no image stored; see [docs/architecture/images.md](docs/architecture/images.md) |
| `src/bs_database/build/`, `schema.sql`, `schema.py` | `bsdb build` (#120): `reader`, `grouping` (ADR 0004 key), `lookups`, `cards`, `effects`, `products`, `images`, `builder` on stdlib `sqlite3`; `build/quality/` (#122): `rules` (SQL, severities error/warning/info), `loader`, `runner`, `report` (`<db-stem>.build_report.json/.md`, `--strict`); `schema.sql` is the schema source (ADR 0011; version 1.1.0, `user_version` 10100 (#215, #231), with the `notices` table (attribution, credit, takedown and data licence texts from `bs_database/notices.py`, rule Q025), with `flavor_en_*`, `card_class_en` and the `quality_rules` and `findings` tables (#184: every rule finding with its entity kind, id and card, written by the build); `card_faces` (#125, [ADR 0014](docs/adr/0014-flip-card-faces-linked-per-number.md)): one row per `X(A)`/`X(B)` number pair); English text rules Q024, Q041, Q042; `regulations` (#233, `build/regulations.py`: `card_regulations` rows for both formats, `regulations` rows and `as_of_min`/`as_of_max` in the build report) with rules Q044, Q056, Q057; Q043 (#209) lists image URLs that `bsdb images check` found dead (`--image-check`, temp table); `printing_images` has only `source_url` (file-metadata columns dropped); see [docs/architecture/build.md](docs/architecture/build.md) |
| `tests/` | pytest suite; `tests/goldens/normalized` and `build_counts.json` are regenerated by `tests/tools/regen_*_goldens.py`; `tests/tools/db_counts.py` prints per-table row counts; `tests/tools/sample_translations.py` (200-row review sample), `unresolved_spans.py` (unresolved bracket spans) and `mt_spike.py` (#153 placeholder spike) are manual quality tools; `tests/tools/parity_report.py <legacy.db> <new.db>` writes the v0.1.0 parity report ([docs/data-model/parity-v0.1.0.md](docs/data-model/parity-v0.1.0.md)) |
| `web/` | The BS Database site, the product front end (#185, restored in #247; [ADR 0013](docs/adr/0013-static-review-browser.md), [ADR 0018](docs/adr/0018-site-is-product-front-end.md)); the deploy serves the released database: plain HTML/CSS/ES modules, vendored sql.js 1.17.0, in-memory `LIKE` search, virtualised table and grid, filters in the URL hash, deckbuilder (epic #246: `deckstore`, `decktoml`/`deckio`, `decklist`/`deckedit`, `deckcheck` validation with CLI parity, checked by `tests/web/deck_parity.py`); run with `gzip -kc data/battle_spirits.db > web/db/battle_spirits.db.gz` and `uv run python -m http.server -d web 8000`; see [docs/architecture/web.md](docs/architecture/web.md) and [docs/design/corecheck.md](docs/design/corecheck.md) |
| `battle_spirits.db` | Build output, untracked and git-ignored |
| `docs/` | Architecture, data model (ER), domain glossary, ADRs |

## Data sources

- batspi.com (JP card pages: primary card data)
- battle-spirits.fandom.com: dropped for v1 (Cloudflare-blocked, R9); see [docs/sources/fandom.md](docs/sources/fandom.md)

Scrape politely: cache raw HTML and rate-limit requests. The policy is defined in E4 #9.

## Docs

Keep the [docs/](docs/README.md) index current. All diagrams are mermaid (erDiagram, classDiagram, sequenceDiagram, stateDiagram-v2, flowchart) and are validated in CI. Every decision gets an ADR in `docs/adr/` with `Status: Proposed`, and only the owner accepts it.
