# Database build (`bsdb build`)

The build ([#120](https://github.com/AleFire99/BS_Database/issues/120), epic [#12](https://github.com/AleFire99/BS_Database/issues/12), [ADR 0011](../adr/0011-schema-sql-source-of-truth-without-migrations.md)) turns the normalized card pages of `data/normalized/` into one SQLite file with the 38 tables of [schema.sql](../../src/bs_database/schema.sql) ([target-schema.md](../data-model/target-schema.md)). It uses only the standard library `sqlite3`; SQLAlchemy and the legacy loader were removed.

```bash
uv run bsdb build [--out PATH] [--built-at ISO8601] [--data-version TAG] [--strict]
```

- `--out` is the database file (default `BSDB_DB_PATH`, `data/battle_spirits.db`). The build always writes a **fresh** file and replaces the old one; it never appends.
- `--built-at` fixes `schema_meta.built_at`, so two builds of the same data are byte-identical.
- `--data-version` sets `schema_meta.data_version`, the release tag of the data (default `dev`; a release passes `vX.Y.Z`).
- It reads `BSDB_NORMALIZED_DIR`, `BSDB_GLOSSARY_DIR` and, for the page hashes, `BSDB_CACHE_DIR`. It makes no network request.
- `--image-check PATH` loads a `check.json` of [`bsdb images check`](images.md) for rule Q043 (default: `<BSDB_IMAGES_DIR>/check.json` when it exists, else none); an unreadable file fails the build. See [Build integration](images.md#build-integration).
- `--strict` also fails the build on quality warnings (info never fails).
- It prints the rows per table, the image association levels and a quality summary, and writes the [build report](#build-report) next to the database.
- Exit code 0 on success (warnings and info do not change it), 1 when the build fails: no normalized pages, invalid glossary, a page of another schema major version, a number in two pages, a quality error (a rule of severity `error`, including a foreign key violation, rule Q001), or a quality warning under `--strict`. The old output file is then untouched.

## Flow

```mermaid
flowchart TD
    NJ[("data/normalized/**/*.json")]
    GL[("data/glossary/*.csv")]
    RAW[("data/cache/html<br/>(raw HTML)")]
    READ["reader<br/>(skip _*, check major version,<br/>number in two pages = error)"]
    GROUP["grouping<br/>(ADR 0004 amendment key)"]
    TMP[("out.tmp")]
    DDL["schema.sql"]
    LOOK["lookups from the glossary"]
    CARDS["cards, numbers, gameplay,<br/>credits, brave and ultimate details"]
    EFF["effects, keywords, effect levels"]
    PROD["products and printings<br/>(merge, fold, fallback)"]
    IMG["printing images<br/>(association cascade)"]
    SRC["source pages and links"]
    REG["deck regulations<br/>(both formats)"]
    QUALITY{"quality rules<br/>+ loader warnings<br/>(error; warning if --strict)"}
    REPORT[("out.build_report.json / .md<br/>(always written)")]
    CHECK{"integrity_check"}
    OUT[("out (os.replace)")]
    FAIL["error: temp deleted,<br/>old file kept"]

    NJ --> READ --> GROUP
    DDL --> TMP
    GL --> LOOK
    TMP --> LOOK --> CARDS --> EFF --> PROD --> IMG --> SRC --> REG --> QUALITY
    GROUP --> CARDS
    RAW --> SRC
    QUALITY --> REPORT
    QUALITY -- ok --> CHECK
    QUALITY -- fails --> FAIL
    CHECK -- ok --> OUT
    CHECK -- bad --> FAIL
```

`build_database` (in `src/bs_database/build/builder.py`) does these steps: write to `<out>.tmp`, run `schema.sql`, set `foreign_keys=ON`, insert everything in **one transaction**, run the quality rules (read-only queries), write their results into `quality_rules` and `findings` (#184, still inside the transaction, after the rules so Q001 never sees them) and map the loader warnings to report findings, commit, run `integrity_check`, then `os.replace` onto the output. A failing finding raises `BuildQualityError` before the commit. On any error the temp file is deleted and the old output stays.

| Module (`bs_database.build`) | Role |
| --- | --- |
| `reader` | Read the documents, sorted by url; checks |
| `grouping` | Card grouping key and `CardGroup` |
| `lookups` | Fill the lookup tables from the glossary, constant `effect_kinds` |
| `cards`, `effects` | Card, gameplay, credits, details; effects, keywords, levels |
| `products` | Products, printings, illustrator rule |
| `images` | Image association cascade, source pages and links |
| `regulations` | `card_regulations` from `banned`, `deck_limit` and `text_deck_limit` ([ADR 0017](../adr/0017-deck-regulation-and-format-legality.md), #233); see [Regulations](#regulations) |
| `diagnostics` | `BuildWarnings` (counted, with examples), `BuildError` |
| `quality` | Rule registry (`rules`), `run_rules`, loader warning severities (`loader`), the report (`report`); see [Quality rules](#quality-rules) |

## Determinism

Ids are assigned in Python from sorted keys, never from the order of the input: lookups by `code`, cards by their first number, card numbers by number, products by key, printings by `(number, product, variant)`, effects in page order per card, source pages by url. Two builds of the same data differ only in `schema_meta.built_at`; the tests also check that reading the documents in reverse order gives the same bytes.

## Rules

| Area | Rule |
| --- | --- |
| Reading | `schema_version` major must be 1. A number in two documents, or one url twice, is an error. `_report.*` files are skipped. |
| Cards | Several numbers share one card only when the hash of `name_jp`, gameplay, effects (position, levels, header, text), conditions and flavor is equal ([ADR 0004 amendment](../adr/0004-card-printing-identity.md#amendment-2026-11-21-63)). Merged entries must share the name. English names, credits and images are not in the key; the member with the smallest number supplies them. |
| Flip faces | After the card numbers have ids, every number ending in `(A)` is paired with the same number ending in `(B)`: one `card_faces` row per pair (front first), in front-number order ([ADR 0014](../adr/0014-flip-card-faces-linked-per-number.md)). A face without its partner gets the `flip_face_unpaired` warning and no row. The full data has 274 rows and no unpaired face. No SQL rule: the loader warning covers it. |
| Card English | Two pairs per card (ADR 0012): `en_source_id`/`en_status_id` come from the entry and describe `name_en`; `flavor_en_source_id`/`flavor_en_status_id` come from the text record and describe `flavor_text_en`. A card without a text record has a `pending` flavor pair. `card_class_en` is read from the gameplay record when present (NULL otherwise). The effect `timing_en` is derived from the glossary (`timings.csv`, exact lookup, NULL when absent), so `card_effects.en_source_id`/`en_status_id` describe `text_en` only (ADR 0012 amendment). The condition English with their pairs (`fusion_conditions_en`, `fusion_en_source`, `fusion_en_status`, `summon_condition_en`, `summon_en_source`, `summon_en_status`) are read the same way; absent keys give NULL and `pending`. |
| `printings.block_icon` | The first non-null icon of the printing's merged rows (documents sorted by URL); two different non-null icons are counted as `printing_block_icon_conflict` ([#131](https://github.com/AleFire99/BS_Database/issues/131) moved the icon from `cards` to `printings`, schema 0.4.0). |
| Colors, families | One row per distinct code; a value without a code is skipped with a warning. |
| Symbols | One row per symbol: a symbol twice on a card (`神(青)神(白)`) gives one row with the counts summed and `variant_jp`, `color_jp` joined with `・` in page order. Reductions use the coded parts only. |
| Levels | One row per level; a repeated level keeps the first. `cores` NULL for a conditional level (`<C2>`) is loaded as is. |
| Credits | `card_credits` of the first member: concept credits first with `role_jp = コンセプト`, then the other credits in page order. |
| Brave / ultimate | `brave_details` (conditions joined by a line break, fusion bonus) and `ultimate_details` (summon condition) for cards of that type. |
| Effect kind | `keyword_line` form gives `keyword_block`; label `メイン` gives `main`, `フラッシュ` gives `flash`; a header starting `【セット中】` gives `set_active`; a `header` with levels gives `level` with a timing and `constant` without; everything else `other`. `effect_kinds` is a constant of the code. The parser splits a level range such as `Lv1-2『召喚時』` into the levels 1 and 2 (like `Lv1・Lv2`), so these effects get their `card_effect_levels` rows and the kind `level` or `constant` ([#133](https://github.com/AleFire99/BS_Database/issues/133)). On the full data 6,676 of 35,019 effects (19.1%) are `other`, down from 6,719 before #133. |
| Effect keywords, levels | A keyword without a code is skipped; a keyword twice in one effect keeps the first; a level not on the card is skipped (all with a warning). |
| Product key | The code; else a name used with exactly one code elsewhere takes that code (`product_name_folded`); else the name. |
| Product merge | Name: most frequent (tie: sorted first). Type: most frequent non-null. Release date: earliest non-null. English name: most frequent. A product with no type at all gets `other` (`product_without_type`). `series` stays NULL. |
| Printing key | `(number, product, variant)`. The first row in `(url, page)` order wins, nulls are filled from later rows, a conflicting rarity keeps the first (`printing_rarity_conflict`). A printing of a number without an entry is skipped. |
| Illustrator | No name: NULL. One name: that name. Several: the one whose note matches the product, variant, note or detail text of the printing; else the only one without a note; else all names joined with ` / `. |
| Images | Each image goes to a printing of its number by a cascade: L0 the number has one printing; L1 the caption names one printing's product; L2 several printings of that product, the variant word of the caption (`シークレット`, `パラレル`, `フルアート`) picks one; L3 no product match, the variant word alone picks a unique printing; L4 first printing of the product (`normal` first); L5 first printing of the number (`normal` first). Several images of one printing and size get `position` 1, 2, ... in page order. |
| Source pages | One row per document: `fetched_at` from the provenance, `parser_version` is the parsed schema version, `content_sha256` is the sha256 of the cached raw HTML (`RawCache`) or, when it is missing, of the normalized document (`source_page_without_raw_html`). Links to cards and products. |
| `notices` | One row per kind (`attribution`, `credit`, `takedown`, `data_licence`), ids 1..4, from the constants of `bs_database.notices` ([#215](https://github.com/AleFire99/BS_Database/issues/215); schema 1.0.0, `user_version` 10000). |
| `formats`, `deck_rules`, `card_regulations` | Schema 1.1.0 ([#231](https://github.com/AleFire99/BS_Database/issues/231), [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md)). `formats` and `deck_rules` are seeded by `schema.sql`; `card_regulations` is empty until [#233](https://github.com/AleFire99/BS_Database/issues/233). `cards.deck_name_key` is `name_jp`, or `<front>／<back>` for both faces of a `card_faces` pair. The view `card_format_legality` derives legality. |
| `schema_meta` | One row ([ADR 0003](../adr/0003-naming-and-schema-versioning.md), [#121](https://github.com/AleFire99/BS_Database/issues/121)): `schema_version` from `PRAGMA user_version` (`major*10000+minor*100+patch`; 0.2.0 since #158); `data_version` from `--data-version`; `built_at` ISO 8601 UTC with `Z`; `source_snapshot` = `batspi <first>..<last fetched date>; <N> pages; normalized <schema>` from the documents' provenance; `generator` = the `bs_database` package version. |

Remaining `other` effects by shape (full build after #133, 6,676 rows):

| Shape | Rows |
| --- | --- |
| Plain block: rules text with no header (sentences, `〔…〕` condition lines, `◆` bullets, `(…)` reminders) | 5,753 |
| Header with a timing and no level (for example `『このスピリットの召喚時』` on a card printed without levels) | 923 |
| Header without level and without timing (keywords or label only) | 0 |

## Data with no column (dropped)

The normalized documents hold values that the schema has no column for. They are not loaded.

- the variant and colour of reduction parts
- printing `section` and `product_href`
- the credits of the other members of a merged card
- `differences` of a page

Loaded by [#130](https://github.com/AleFire99/BS_Database/issues/130), as nullable columns: `cards.deck_limit`, `cards.reduction_plain`, `cards.overclock_count_min`, `cards.overclock_bp_bonus`, `cards.overclock_condition_jp`, `cards.flavor_note_jp`, `printings.detail_jp` and `printings.note_jp`. Card-level values are constant inside a group (they are in the ADR 0004 key), so the first member supplies them. When duplicate printing rows merge, the distinct non-empty `detail_jp` and `note_jp` values are kept in first-seen order and joined with a newline.

Concept credits are loaded (`card_credits`, role `コンセプト`).

## Regulations

[#233](https://github.com/AleFire99/BS_Database/issues/233). After the source pages, `build/regulations.py` turns the normalized facts of every card into `card_regulations` rows for **both** formats (`formats` and `deck_rules` are seeded by `schema.sql`): `banned` is source `type_mark` with status `banned` and 0 copies; else `deck_limit` n is `limited` n (`type_mark`); `text_deck_limit` is `card_text` with its status and `max_copies`. Missing fields (older normalized data) mean no regulation. Cards that share a `deck_name_key` (errata, remakes, flip faces) count together: per key, format and source the most restrictive fact wins (banned, then the smaller limit, then unlimited), and rules Q044 and Q057 report the disagreements. `as_of` is the latest `source_pages.fetched_at` date (`YYYY-MM-DD`) among the card pages of the cards with that key. The per-card facts are kept in the temporary table `temp.regulation_inputs` (like `temp.image_check`, never in the file) for rule Q044. The `notices` table is not used: it holds fixed attribution texts checked by Q025 and the release checks, while the list date changes per build; it is in the build report instead (`regulations`). One query answers legality: the view `card_format_legality`.

## Quality rules

[#122](https://github.com/AleFire99/BS_Database/issues/122). A finding has a severity:

| Severity | Effect |
| --- | --- |
| `error` | Fails the build (exit 1, old database kept). |
| `warning` | Reported; fails the build only with `--strict`. |
| `info` | Reported, never fails, not even with `--strict`. |

There are two sources. **Rules** (`bs_database.build.quality.rules`, ids `Q0xx` errors, `Q03x` warnings, `Q05x` info) are read-only SQL queries on the finished database; each returns one row per violation with four columns (see [Findings table](#findings-table)), and the runner counts the rows and keeps three examples. **Loader warnings** (`bs_database.build.quality.loader`) are the repairs the loaders count while inserting; each kind has a severity in `LOADER_KINDS`, and a test fails if a kind used in `build/*.py` is not mapped. "Full" is the count on the full local data (13,480 pages, 2026-11-22); the fixtures have no error.

| Id | Severity | What | Full |
| --- | --- | --- | ---: |
| Q001 | error | A foreign key points to a missing row (`PRAGMA foreign_key_check`) | 0 |
| Q002 | error | A card has no card number | 0 |
| Q003 | error | A card number has no printing | 0 |
| Q004 | error | A card has a blank Japanese name | 0 |
| Q005 | error | An effect has blank text | 0 |
| Q006 | error | A product has a blank Japanese name ([#138](https://github.com/AleFire99/BS_Database/issues/138), a printing of P14-32, fixed) | 0 |
| Q007 | error | A card has no levels, or a magic card has some | 0 |
| Q008 | error | A brave or ultimate card lacks its details row, or another card has one | 0 |
| Q009 | error | A card that is not magic has no colour | 0 |
| Q010 | error | A card or product has no source page | 0 |
| Q011 | error | An effect is linked to a level of another card | 0 |
| Q012 | error | The effect positions of a card do not run 1..n | 0 |
| Q013 | error | A `level` or `constant` effect is linked to no level | 0 |
| Q014 | error | Cost outside 0..50 (real maximum 30) | 0 |
| Q015 | error | Level outside 1..10 (real maximum 6) | 0 |
| Q016 | error | Cores outside 0..30 (real maximum 20) | 0 |
| Q017 | error | Battle points outside 1..999,999 (real 290..530,000) | 0 |
| Q018 | error | A symbol or reduction count outside 1..9, or more than 9 symbols on a card | 0 |
| Q019 | error | A release date is not `YYYY-MM-DD`, a fetch time is not ISO 8601, or `built_at` is not UTC with `Z` | 0 |
| Q020 | error | English text with a `pending` or `failed` status (ADR 0005) | 0 |
| Q021 | error | A `machine` or `reviewed` status without English text | 0 |
| Q022 | error | English text without a source, or a source without English text | 0 |
| Q023 | error | Two products without a code share a name (`UNIQUE(code)` allows it) | 0 |
| Q024 | error | English text (any `*_en` column) with placeholder residue (`<k`, `</k`, `/>`, `⟦`, `{N}`) left by the protection ([#160](https://github.com/AleFire99/BS_Database/issues/160), ADR 0012) | 0 |
| Q025 | error | The `notices` table lacks the `attribution` or the `credit` row ([#215](https://github.com/AleFire99/BS_Database/issues/215)); one row per missing kind | 0 |
| Q030 | warning | A card has no English name | 0 |
| Q031 | warning | A product (with a name) has no English name | 0 |
| Q032 | warning | A family has no English name | 0 |
| Q033 | warning | A family is used by no card | 0 |
| Q034 | warning | A keyword is used by no effect | 28 |
| Q036 | warning | A spirit level has no battle points | 2 |
| Q037 | warning | The cores of a card decrease at a higher level | 0 |
| Q038 | warning | A source page is linked to no card and no product | 0 |
| Q039 | warning | The levels of a card have a gap | 0 |
| Q040 | warning | A printing detail or note has an empty `「」` or a `<X>` rarity mark left in it ([#144](https://github.com/AleFire99/BS_Database/issues/144); the 2 real rows print a `<6>` icon in prose and text after the rarity) | 2 |
| Q041 | warning | A `machine` English text that keeps Japanese outside `【】《》〔〕『』「」` (bracketed Japanese is an unresolved span, allowed; [#160](https://github.com/AleFire99/BS_Database/issues/160)) | 28 |
| Q042 | warning | More than 2% of the effect texts have the `failed` status (the `--strict` bar of `bsdb normalize`, ADR 0012 decision 9; one row, quiet at or below 2%; [#160](https://github.com/AleFire99/BS_Database/issues/160)) | 0 |
| Q043 | warning | An image URL that `bsdb images check` found dead (`not_found` or `not_image`); one row per `printing_images` row, entity kind `printing_image`. Needs a check report (`--image-check`); without one the rule has no rows ([#209](https://github.com/AleFire99/BS_Database/issues/209)) | not run |
| Q044 | warning | Cards that share a deck name key disagree on one regulation source (some have it, others not, or different limits); the most restrictive is loaded ([#233](https://github.com/AleFire99/BS_Database/issues/233)) | 0 |
| Q057 | info | The type mark and the card text of one name give different regulations (the type mark wins; the one real case is BooBooマン, mark limit 20 against text "any number") | 1 |
| Q050 | info | An effect has no English text yet (ADR 0005, text first) | 185 |
| Q051 | info | An `other` effect starts with `Lv`: after [#133](https://github.com/AleFire99/BS_Database/issues/133) these are rules sentences such as `Lv1のスピリットすべて…`, not headers | 7 |
| Q052 | info | A symbol colour is not one of the card colours | 35 |
| Q053 | info | A printing has no image | 6,470 |
| Q054 | info | A card has no image on any printing | 23 |
| Q055 | info | A spirit, brave or ultimate card has no effects | 365 |
| Q056 | info | Regulation rows loaded and the range of their `as_of` dates; one aggregate row ([#233](https://github.com/AleFire99/BS_Database/issues/233)) | 1 (354 rows, 2026-11-15..2026-11-16) |

Q034 also counts the `フラッシュ` and `メイン` keyword rows (#157): they are header-only words, never used as `【】` keywords. It also counts the `召喚条件` row (#172, used only to translate summon conditions) and the 25 text-only rows of #172 (bare `【アクセル】`, team names and the like): they are "unused" because Q034 only sees the keywords the parser extracts into `card_effect_keywords`, while these rows only serve the English effect text.

Q035 is not used. Rules that were rejected: keys that `UNIQUE` already covers, "a number belongs to two cards" (the schema makes it impossible), reduction above cost (155 real cards), product date ranges.

Loader warning kinds (the key is the finding id). In both tables "Full" is the count on the full data of the [#161](https://github.com/AleFire99/BS_Database/issues/161) run (2026-12-01, after the English text translation); the rules Q024, Q041 and Q042 are the English quality rules of [#160](https://github.com/AleFire99/BS_Database/issues/160):

| Kind | Severity | Meaning | Full |
| --- | --- | --- | ---: |
| `color_unmapped`, `symbol_unmapped` | error | A closed-lookup value without a glossary code was skipped | 0 |
| `family_unmapped`, `keyword_unmapped` | warning | A family or keyword without a glossary code was skipped | 0 |
| `level_duplicate`, `effect_position_invalid`, `keyword_duplicate` | warning | A repeated level, effect position or keyword, first kept | 0 |
| `effect_level_missing` | warning | An effect level that is not a level of the card, skipped | 1 |
| `product_name_conflict`, `product_type_conflict` | warning | A product with several names or types, the rule picked one | 4, 1 |
| `product_without_type` | warning | A product with no type, set to `other` | 70 |
| `printing_rarity_conflict` | warning | Two different rarities for one printing | 8 |
| `printing_number_unknown` | warning | A printing of a number with no card entry, skipped | 0 |
| `image_without_printing` | warning | An image of a number without printings, skipped | 0 |
| `flip_face_unpaired` | warning | A `(A)` or `(B)` number without its partner, no `card_faces` row | 0 |
| `source_page_without_raw_html` | warning | The raw HTML was not in the cache; the hash is of the normalized document | 0 |
| `printing_block_icon_conflict` | info | A printing whose merged rows have different block icons ([#131](https://github.com/AleFire99/BS_Database/issues/131)) | 0 |
| `image_fallback_first_of_product` (L4), `image_fallback_first_of_number` (L5) | info | Weak image association | 3, 1,662 |
| `printing_duplicate_merged` | info | Duplicate printing rows merged | 175 |
| `product_name_folded` | info | A name-only row joined a product by its code | 69 |
| `symbol_merged` | info | The same symbol twice on a card, merged | 2 |

The full build of the #161 run has status `ok`: 0 errors, 9 warning findings (144 occurrences) and 12 info findings. [#138](https://github.com/AleFire99/BS_Database/issues/138) is closed, so Q006 no longer fires.

## Findings table

[#184](https://github.com/AleFire99/BS_Database/issues/184). The build stores every rule finding in the database, so a consumer (the review page, [ADR 0013](../adr/0013-static-review-browser.md)) can list them per card without the report. `quality_rules` has one row per rule that ran (also those without findings: id, severity, title). `findings` has one row per violating row of a rule (`rule_id`, `entity_kind`, `entity_id`, `card_id`, `example`), so its row count per rule equals the `count` of the report.

Every rule query returns exactly four columns, in this order:

| Column | Content |
| --- | --- |
| `example` | The short text of the report examples (whitespace collapsed). |
| `entity_kind` | `card`, `effect`, `card_number`, `printing`, `printing_image`, `card_level`, `product`, `family`, `keyword` or `source_page`; NULL for an aggregate row (Q042, the `schema_meta` row of Q019, and Q001, whose rows are mixed tables). |
| `entity_id` | The primary key of that entity (the `card_numbers` id for `card_number`); NULL when no single entity is meant (aggregates, and the duplicated product names of Q023). |
| `card_id` | The card the finding belongs to when there is one (through numbers, printings, effects or levels), else NULL. |

Rules that mix kinds set the kind per branch: Q010 (card or product), Q018 (always the card), Q024 and the English text rules Q020 to Q022, Q041 (card name, flavor and class, brave and ultimate conditions map to the card; effect text and timing to the effect; product and family to themselves).

## Build report

Every build writes `<db-stem>.build_report.json` and `<db-stem>.build_report.md` next to the output database (`battle_spirits.build_report.json` for `battle_spirits.db`), also when it fails on quality findings (then there is no new database). Both are deterministic: no timestamp, findings sorted by severity then id, atomic writes.

JSON (`schema_version` `1.1.0`, `regulations` added by #233):

| Key | Content |
| --- | --- |
| `schema_version` | Report format version |
| `database` | File name of the database |
| `strict` | Whether `--strict` was used |
| `status` | `ok`, or `failed` (an error, or a warning under `--strict`) |
| `summary` | Per severity (`error`, `warning`, `info`): `findings` (distinct ids) and `occurrences` |
| `findings` | List of `id`, `severity`, `origin` (`rule` or `loader`), `title`, `count`, `examples` (up to 3) |
| `tables` | Rows per table |
| `regulations` | `rows` of `card_regulations` and `as_of_min`, `as_of_max` (null when empty); the Markdown file has a line "Deck regulations" when there are rows |
| `image_check` | Only when a check report was used: `path`, `checked_at` (from the file) and `results` (number of URLs) |

The report has no translation coverage key. Coverage of the English texts is in the normalize report (`translation.texts`, see [normalization.md](normalization.md#report)); on the build side Q042 warns when more than 2% of the effect texts are `failed`, Q041 flags machine texts that kept Japanese and Q050 counts the effects with no English yet.

The Markdown file has the same data as a summary table and a findings table; `|` and line breaks in examples are escaped.

The report format is unchanged by #184 except that `tables` lists the two new tables. **Loader warnings are not stored in `findings`**: they are counted while inserting and have no entity to point at, so they are only in the report.

## In CI

The `db-build` job of [ci.yml](../../.github/workflows/ci.yml) ([#123](https://github.com/AleFire99/BS_Database/issues/123)) is a required check. It works in four steps:

1. It builds the database from the 32 normalized goldens (`BSDB_NORMALIZED_DIR=tests/goldens/normalized`) with a fixed `--built-at`. The build is non-strict, so only an error-severity finding fails the job.
2. It builds a second time and compares the two files with `cmp`, so any non-determinism fails the job.
3. It appends `fixtures.build_report.md` to the job summary.
4. It uploads the report and the database as the artefact `fixture-db-build`, even when the build fails.

The full-data build stays local, because `data/normalized` is not in the repository.

## Measured on the full local data

The #161 run ([translation/quality-v0.6.0.md](../translation/quality-v0.6.0.md), 2026-12-01), offline: 13,480 pages, 14,693 cards for 14,715 numbers (22 cards with two numbers), 1,024 products, 24,108 printings (175 duplicate rows merged), 34,977 effects (185 with no English text), 41,234 printing images (L4 3, L5 1,662), 13,480 source pages. `foreign_key_check` is empty and `integrity_check` is `ok`.

## Parity with v0.1.0

[data-model/parity-v0.1.0.md](../data-model/parity-v0.1.0.md) ([#124](https://github.com/AleFire99/BS_Database/issues/124)) compares this build with the legacy v0.1.0 database table by table and field by field, and explains every difference. It is produced by `tests/tools/parity_report.py`.
