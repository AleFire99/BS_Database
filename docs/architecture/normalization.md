# Normalization (`bsdb normalize`)

The normalization stage ([#93](https://github.com/AleFire99/BS_Database/issues/93), [ADR 0008](../adr/0008-normalization-and-translation.md)) turns the Japanese parsed pages of `data/parsed/` into records shaped like the [target schema](../data-model/target-schema.md), with a glossary code for every Japanese glyph. It is non-destructive: it reads `data/parsed/` and `data/glossary/`, and writes `data/normalized/`. Card names, product names and families get a machine translation through the [translator](translation.md) ([#94](https://github.com/AleFire99/BS_Database/issues/94), wired in [#95](https://github.com/AleFire99/BS_Database/issues/95)); effect text, flavor text and the fusion and summon conditions follow in a protected second phase ([#159](https://github.com/AleFire99/BS_Database/issues/159), [ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md)). Without the quickmt model the run is offline.

## Flow

`normalize_tree` reads the parsed tree twice, so it never holds every page in memory. Pass 1 normalizes each page and keeps only the Japanese texts that need an English name or an English text. The translation runs in two phases on the same cached engine and the same `--max-chars` budget: phase 1 translates families, card names and product names (unprotected, ADR 0008); the `「…」` card name map is then built from the batspi names and the machine names of phase 1; phase 2 translates the conditions, effects and flavors behind term protection. Pass 2 normalizes again, applies both result sets and writes. A page that fails sends nothing to the translator.

```mermaid
flowchart LR
    PARSED[("data/parsed/source/sha.json")]
    GLOSS[("data/glossary/*.csv")]
    NORM1["pass 1: normalize_page<br/>(pure)"]
    CHECK{"closed unmapped<br/>term?"}
    FAIL["page counted as failed<br/>(not written)"]
    REQ["collect_requests<br/>(pure)"]
    TR["phase 1: families, names, products<br/>(cache, then engine, unprotected)"]
    MAP["card name map<br/>(batspi names win, then machine names)"]
    TXT["phase 2: conditions, effects, flavors<br/>(same cache and budget, protected)"]
    NORM2["pass 2: normalize_page<br/>+ apply_translations<br/>+ apply_text_translations"]
    WRITE["atomic_write"]
    OUT[("data/normalized/source/sha.json")]
    REPORT[("data/normalized/_report.json and .md")]

    PARSED --> NORM1
    GLOSS --> NORM1
    NORM1 --> CHECK
    CHECK -- yes --> FAIL
    CHECK -- no --> REQ --> TR --> MAP --> TXT --> NORM2
    GLOSS --> TXT
    PARSED --> NORM2
    NORM2 --> WRITE --> OUT
    FAIL --> REPORT
    TXT --> REPORT
```

## Modules

| Module | Role |
| --- | --- |
| `bs_database.normalize.records` | Frozen, slotted record dataclasses, `UnmappedTerm` and `UnmappedCollector` |
| `bs_database.normalize.rules` | Pure mapping rules: closed codes, colours, symbols, rarity, variant, product type, family re-join and keywords |
| `bs_database.normalize.translation` | Pure helpers: `collect_requests`, `collect_texts` and `apply_translations(page, results)` for names, then `TextRequests`, `collect_text_requests` and `apply_text_translations(page, results)` for effects, flavors and conditions |
| `bs_database.normalize.protection` | `build_protection(glossary, card_names)` gives the `ProtectionConfig` (resolver and symbol glyphs) and `card_name_map(batspi, machine)` the `「…」` name map; the timings map drops `『』` from key and value |
| `bs_database.normalize.pipeline` | `normalize_page(page, glossary)` (pure: no I/O, no settings) and `normalize_tree(parsed_dir, normalized_dir, glossary, translator, text_translator=None)`; the translator is required, tests pass `NullTranslator()`; `text_translator(card_names)` builds the phase 2 translator (`None` leaves the texts `pending`) |
| `bs_database.normalize.report` | `build_report`, `render_json`, `render_markdown` and `write_report` for `_report.json` and `_report.md` |
| `bs_database.ingest.parsed_store.read_card_page` | Rebuilds a `CardPage` from a parsed file; rejects another `schema_version` ("re-parse from the HTML cache") |

The output path is `normalized_dir/<source>/<sha>.json`, the same stem as the parsed file. Writes are atomic and the text is `json.dumps(ensure_ascii=False, indent=2)` plus a newline, so two runs give byte-identical files. Normalized files whose parsed source was deleted are not pruned.

## Rules

- **Closed kinds** (`colors`, `symbols`, `card_types`, `rarities`, `variants`, `product_types`, and since #155 `timings` and `card_classes`): a value with no glossary entry is an **error**. The page is not written, it is counted as failed, and the run continues. `timings.csv` (117 rows: the 95 `timing_jp` values and 22 in-text-only spans: 21 come from the review, and `『ブロックできない』` was added by hand because the review's suffix filter does not list it) and `card_classes.csv` (契約, トークン) fill `timing_en` (the effect's `timing_jp`, brackets included) and `card_class_en` (the gameplay's `card_class_jp`, `None` stays `None`) by an exact lookup (#157).
- **Families.** The parser splits on `・`; adjacent tokens are re-joined when the joined text is a glossary family marked `no_split`. Tokens are stripped of surrounding whitespace first (a family with a trailing space is the same family; keyword names too). Order is source order, duplicates removed. A family with no glossary row gets `code = None` and an unmapped **warning**. A row whose `code` is still empty is **uncurated** (ADR 0008, D7): `code = None`, listed apart from unmapped terms, never a warning. A glossary `en` gives `en_source = manual`, `en_status = reviewed`; without one, `en = None`, `en_source = None`, `en_status = pending`.
- **Keywords.** No row gives `code = None` and an unmapped warning; a row with an empty `code` is uncurated.
- **Rarity.** `None` stays `None`; a value missing from the glossary is a closed error.
- **Variant.** The printing note is looked up in `variants`; a miss means `normal` and is never unmapped (ADR 0008, D5).
- **Product type.** A `product_types` title marker contained in the product name gives the code (ADR 0008, D6). Without a marker, the **longest** prefix of the printing's `product_code` listed in `product_code_prefixes.csv` gives the code (ADR 0008, D9): `26RBS`, `BS`, `BSC` are `booster`, `SD` is `starter`, `26RCB`, `CB`, `CBX` are `collab`, `PB`, `PC` are `other`. So `BSC` wins over `BS` and `26RBS` over `BS`. Without a code match, the **longest** keyword of `product_name_keywords.csv` contained in the product name gives the code (ADR 0008, D10). Both sides are NFKC-normalised before matching, the match is a plain substring test on the Japanese name, and a length tie goes to the first row of the file. Examples: `ウエハース` is `food`, `ショップバトル` is `promo`, `付録` is `magazine`, `クロスオーバー` is `digital`, `BOX` and `セット` are `other`. So `バトスピショップバトルリニューアルパック` is `promo` (`ショップバトル` beats `パック`). Resolution order: title marker, code prefix, name keyword, else `None`. A name keyword is a heuristic: a product that a keyword mistypes gets a longer keyword that wins (see `Vジャンプカップ`).
- **Glossary-derived English (#157).** `timing_en`, `card_class_en` and `header_en` are copied or composed from the curated glossaries, so they carry no provenance fields of their own: they are implicitly source `manual`, status `reviewed` ([ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md), amendment of 2026-12-01). The effect's `en_source`/`en_status` stay for `text_en`.
- **Header grammar.** `header_en` is composed from `header_jp` for headers of every form; it exists only in `data/normalized` (the database has no header column). Tokens keep their source order and are joined by one space: `Lv1・Lv2` and a range such as `Lv1-2` verbatim (so `Lv1・Lv2 『When this Spirit attacks』`), a `『timing』` from `timings.csv` (brackets kept), `【keyword】` or `【keyword：N】` from `keywords.csv` as `【En】` or `【En: N】` (digits only), the words `フラッシュ` and `メイン` from `keywords.csv` (`Flash`, `Main`), and `：` as `:` glued to the previous token (`Lv2：フラッシュ『…』` is `Lv2: Flash 『…』`). Anything else (`《…》`, `〔…〕`, a non-numeric parameter such as `【バースト：条件】`, an unknown keyword, loose text) leaves `header_en = None`. A bare level header (`Lv1・Lv2`) gets `header_en == header_jp`: a non-null `header_en` is composed, not necessarily translated. This is counted in the report, never an error and never a `--strict` failure. As measured in #157, about 81% of the effects composed (not re-measured since the text translation of #159); the largest residue is `《…》`, a follow-up that can reuse the span rules of the effect-text translation.
- **English texts.** `name_en` is set only when the batspi `<h3>` printed one (source `batspi`, status `reviewed`). Card names, product names and families that have no English name yet are translated (see below). Effect text, flavor text and the fusion and summon conditions are translated in phase 2 (see below); without an engine they stay `None` with status `pending`.

## Translation

Phase 1 translates names, product names and families without term protection; the texts of phase 2 use it (see [Texts](#texts-phase-2) and [translation.md](translation.md#term-protection)).

Lookup order: a glossary family `en` stays (`manual`, `reviewed`); a name printed by batspi stays (`batspi`, `reviewed`); everything else goes to the cache, then the engine. Requests are ordered families, then card names, then product names, each sorted by Japanese text, so short family names are never starved by `--max-chars`. A `machine` result sets `en`, `en_source = machine` and `en_status = machine`. A `failed` or `pending` result leaves `en = None`, no source, and that status. With the `NullTranslator` the output has no machine text (equal to the goldens).

### Texts (phase 2)

Phase 2 sends every distinct effect `text_jp`, `flavor_jp`, fusion condition item and `summon_condition_jp` in one deduplicated call, ordered conditions, then effects, then flavors (each sorted), so the short high-value texts are funded first when `--max-chars` runs out. Names stay unprotected. The call goes through `ProtectedTranslator` on the same `CachedTranslator` as phase 1 (`factory.protected(base, config)`), so the glossary terms, symbols and `「…」` names are masked and restored, and the cache is keyed on the masked lines. Under the `NullTranslator` nothing is wrapped and nothing is sent.

- **Card name map.** Every `name_jp` with an English name: batspi names win over the machine names of phase 1; a `failed` or `pending` name is left out, so the span is romanised. A machine name in an effect text is the same as the card's own `name_en`.
- **Timings.** `『…』` spans resolve through `timings.csv` with the brackets stripped from key and value, because the resolver wraps with the source brackets (no `『『…』』`).
- **Status.** `machine` sets `text_en`, `en_source = machine`, `en_status = machine`; `failed` and `pending` leave the English `None` with that status. A condition row (the fusion list, the summon condition) is `machine` only if every item is; any `failed` makes it `failed`, else any `pending` makes it `pending`, and then `fusion_conditions_en` or `summon_condition_en` is `None`. Absent conditions stay `None`/`None`/`pending`.
- **Strict.** `--strict` also fails when more than 2% of the distinct texts are `failed` (the ADR 0012 bar); `pending` never fails.

## Curation and review

The glossaries were curated in [#96](https://github.com/AleFire99/BS_Database/issues/96) from the full scrape. `bsdb glossary review --legacy-db <v0.1.0 battle_spirits.db> [--out DIR]` reads `data/normalized/` and the glossary and proposes rows for the owner. It writes `review.md` plus `families.csv`, `keywords.csv`, `family_legacy_en.csv`, `timings.csv` and `card_classes.csv` into `data/review/` (default) and changes nothing under `data/glossary/`. A family's English name is proposed from, in order: the glossary row, a fandom name (with `--fandom`), a strong legacy link through an alias, a strong legacy link, the machine translation. A legacy link is *strong* with at least 2 votes and at least 80% of the votes of that Japanese family; a weak link only lists its candidates. Keywords get an English name only from fandom. The owner copies the CSVs and fills the rest by hand, see [CONTRIBUTING](../../CONTRIBUTING.md#curating-with-the-review-command). The *Mapped* column of the prefix table applies the prefix rule only. A product with a title marker (for example the collab starter `SD54`) can show `starter` there while normalize gives `collab`; the *Unresolved* count uses the full rule. Fandom names are described in [Glossary review and fandom names](#glossary-review-and-fandom-names).

## Known gaps

After the full re-parse ([#108](https://github.com/AleFire99/BS_Database/issues/108), [#109](https://github.com/AleFire99/BS_Database/issues/109)) and its curation ([#112](https://github.com/AleFire99/BS_Database/issues/112)): 13,480 card pages normalized with **0 unmapped terms**, and `bsdb normalize --strict` exits 0 on the full data. The batspi typo `呪滅劇` is a keyword row of its own that points to *Spell Blight* (呪滅撃).

Every printing **with** a product code resolves to a product type. The 5,677 printings in products **without** a product code (campaign cards, shop battles, events, premium boxes) were typed by the product-name keyword rule (ADR 0008, D10, [#107](https://github.com/AleFire99/BS_Database/issues/107)), except **131 printings** in 83 product names (`ばんろび広場`, `アルティメットバトル01'`, `MUSIC DECK`, card names used as product names) that keep `product_type_code = null`. `bsdb glossary review` lists them in the *Untyped products* table.

## Normalized document

```text
{
  schema_version: "1.5.0",
  parsed_schema_version, url, provenance,        # provenance copied from the parsed file
  page: {
    url, title_jp, differences, images,           # as parsed
    entries: [ {number, name_jp, name_en, en_source, en_status,
                gameplay: {card_type_jp, card_type_code, card_class_jp, card_class_en, type_mark_jp,
                           colors[{jp, code}],
                           symbols[{symbol_jp, symbol_code, count, variant_jp, color_jp}], reduction,
                           families[{jp, code, en, en_source, en_status}], ...},
                banned, text_deck_limit,        # 1.5.0, see below
                text: {effects[{keywords[{bracket, name_jp, code, parameter_jp}],
                                timing_jp, timing_en, header_jp, header_en, text_jp, text_en, ...}], flavor_jp, flavor_en, fusion_conditions_en, summon_condition_en, other_credits[{role, name, note}], ...}} ],
    printings: [ {number, product_name_jp, product_name_en, product_type_code,
                  rarity_jp, rarity_code, variant_jp, variant_code, ...} ],
    unmapped: [ {kind, jp, number} ],             # no glossary row; deduplicated and sorted
    uncurated: [ {kind, jp, number} ]             # row without a code yet (1.1.0, ADR 0008 D7)
  }
}
```

`unmapped` and `uncurated` are part of the page, so the result stays pure. A loader ([#12](https://github.com/AleFire99/BS_Database/issues/12)) that reads normalized schema 1.1.0 must read or ignore `uncurated`.

Normalized schema 1.2.0 ([#108](https://github.com/AleFire99/BS_Database/issues/108), [ADR 0010](../adr/0010-parsed-schema-type-marks-levels-symbols-credits.md)) is additive: `card_class_jp`, `type_mark_jp`, `variant_jp`, `color_jp`, `other_credits` and the `count_condition`/`note` of a level are carried through as the literals of the page, with no glossary mapping yet (curating contract classes, marks and credit roles is a follow-up). A parsed tree in schema 2.0.0 must first be rebuilt with `bsdb scrape --offline --reparse`.

Normalized schema 1.3.0 ([#157](https://github.com/AleFire99/BS_Database/issues/157)) is additive: `timing_en` and `header_en` on an effect and `card_class_en` on the gameplay. The builder only compares the major version.

Normalized schema 1.4.0 ([#159](https://github.com/AleFire99/BS_Database/issues/159)) is additive: `fusion_conditions_en` (a list of strings or `None`), `fusion_en_source`, `fusion_en_status`, `summon_condition_en`, `summon_en_source` and `summon_en_status` on the text. The six keys are always written (`None`, `None`, `pending` until translated). `text_en` and `flavor_en` keep their keys and now get machine text.

Normalized schema 1.5.0 ([#232](https://github.com/AleFire99/BS_Database/issues/232), [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md)) is additive and sits on the entry, next to `gameplay` and `text`: `banned` (`true` when `type_mark_jp` is exactly `禁止カード`) and `text_deck_limit`, `{status: "unlimited" | "limited" | "banned", max_copies: int | null}` or `null`, read from the Japanese effect texts by `normalize/regulation.py` (`デッキに何枚でも入れることができる`, `デッキにN枚まで入れることができる`, `デッキにN枚しか入れられない`, and `このカードはデッキに入れられない` as `banned` with 0 copies; effects that only search or return cards do not match). `deck_limit` and `type_mark_jp` keep their meaning. `bsdb glossary review` reads exactly the current version, 1.5.0. The build does not load the two fields yet ([#233](https://github.com/AleFire99/BS_Database/issues/233)).

## CLI

`bsdb normalize [--strict] [--max-chars N]` reads `glossary_dir` and `parsed_dir`, writes `normalized_dir` and prints four lines:

```text
Normalized N pages, K unmapped terms (C closed), U uncurated terms
Translation (engine): M machine, P pending, F failed
Texts: M machine, P pending, F failed of N distinct
Report: <normalized_dir>/_report.md
```

Exit 1 when a page failed (a closed unmapped term or an unreadable file), the glossary is invalid, the parsed directory is missing, or `--strict` is set and a family or keyword has no glossary row, or more than 2% of the distinct effect, flavor and condition texts are `failed`. Pages are written even when strict fails. Uncurated terms, `pending` translations and failed names never fail strict: they depend on the model and the budget. A long run logs a progress line every 100 chunks of 50 texts and can be interrupted: the cache commits every chunk, so a rerun resumes. `--max-chars 0` means cache only; a negative or non-numeric value exits 2. There is no `--no-translate`: no key means offline.

## Report

`_report.json` and `_report.md` sit at the root of `normalized_dir`, outside the `*/*.json` page glob. They are deterministic (no timestamps, everything sorted); engine call statistics depend on the cache and go to the log and stdout instead. See [CONTRIBUTING](../../CONTRIBUTING.md#reading-the-normalize-report).

```text
{schema_version, engine, pages: {written, failed: [paths]},
 unmapped: {closed: [Term], warnings: [Term]}, uncurated: [Term],
 headers: {composed, uncomposed, residues: [{residue, effects}]},   # top 10, from report schema 1.2.0
 translation: {families|names|products|effects|flavors|conditions:
                 {distinct, from_glossary_or_batspi, chars_to_translate, machine, pending, failed},
               texts: {distinct, machine, pending, failed, failed_share, limit}}}   # from report schema 1.3.0
Term = {kind, jp, pages, samples: [up to 5 sorted URLs]}
```

`chars_to_translate` is the number of Japanese characters in the distinct texts of that category that still need the engine (no glossary or batspi name), which sizes a run and the `--max-chars` budget. The Markdown report shows only the first sample of each term; the JSON keeps up to 5. `headers` counts the effects of the written pages whose `header_jp` did (`composed`) or did not (`uncomposed`) compose, with the top residues (`《…》`, `〔…〕`, `【name：…】` for a non-numeric parameter, an unknown token) by effect count. Report schema 1.3.0 ([#160](https://github.com/AleFire99/BS_Database/issues/160), additive) counts the effect, flavor and condition texts per field as distinct Japanese strings (`from_glossary_or_batspi` is always 0 there; `conditions` is the fusion and summon conditions together). `texts` is their union, so a string used in two fields counts once: the same denominator as the `--strict` check and the `Texts:` stdout line, with `failed_share` and the 2% `limit`. The Markdown table has a `Failed %` column and a `total texts` row. Terms and translation counts describe the parsed tree as pass 1 read it; the written and failed page counts are final (a page that changes or breaks between the two passes is counted as failed).

## Glossary review and fandom names

`bsdb glossary review --legacy-db <db>` ([#96](https://github.com/AleFire99/BS_Database/issues/96)) proposes glossary rows from `data/normalized` for the owner and never changes `data/glossary`. Two optional steps add fandom names ([ADR 0009](../adr/0009-fandom-api-glossary-names.md), [#104](https://github.com/AleFire99/BS_Database/issues/104), [fandom dossier](../sources/fandom.md)):

```mermaid
flowchart LR
    API["fandom api.php (names only)"] -->|"bsdb glossary fandom"| JSON["data/review/fandom_names.json"]
    JSON -->|"--fandom"| REV["bsdb glossary review"]
    NORM["data/normalized"] --> REV
    LEG["legacy v0.1.0 snapshot"] --> REV
    REV --> OUT["review.md and ready-to-copy CSVs"]
```

- `bsdb glossary fandom [--out DIR]` reads `Category:Family`, `Category:Keywords` and the `Card Rarity` page (about 20 requests, cached, 0 when cached) and writes `fandom_names.json`: `families` and `keywords` (`jp`, `en`, `romaji`, `title`), `rarities` (`jp`, `en`, `letter`), `unmatched` page titles and `requests_made`. A 403 or challenge page exits 3.
- `bsdb glossary review --fandom FILE` is optional. Family English name priority: glossary, fandom, legacy alias, legacy snapshot, machine. A fandom name that differs from the proposal is listed in Candidates. Keywords take the fandom English name when it matches (NFKC key, whitespace ignored). Codes are proposed from the fandom romaji (slugified, macrons stripped), falling back to the slug of the English name; a code wanted twice is left blank and flagged. Rows that came from fandom carry `notes` = `fandom: <page title>`. `review.md` gets a rarity table (fandom JP, letter, EN, matching batspi rarity) and a line with the family count per source.
- Without `--fandom` the output is as before.

## Tests

- Unit tests per rule on a hand-built glossary (`tests/test_normalize_rules.py`).
- Goldens in `tests/goldens/normalized/` for every card fixture: HTML, parse, parsed store, `normalize_tree`. They are regenerated only by `uv run python tests/tools/regen_normalized_goldens.py`, never by a pytest flag.
- Idempotency (byte-equal reruns) and a hash check that `parsed/` is untouched.
- The goldens are regenerated after the #96 curation, so they carry the curated codes and English family names.
- Phase 2 with a scripted engine below `ProtectedTranslator`: success, failed, pending, budget 0 and a partial budget (conditions first), one call per phase, the name map reaching a `「…」` span, the timings map without double brackets, and Null output equal to the output without a text phase except for the new keys.
- Translation helpers, the report and a fake engine over the fixtures: the second run makes zero engine calls and its pages and `_report.json` are byte-equal.
- Quality tools run by hand on local data, not in CI: `tests/tools/sample_translations.py` (draw and score the 200-row review sample, #161), `tests/tools/unresolved_spans.py` (bracket spans no glossary resolves) and `tests/tools/mt_spike.py` (the #153 placeholder spike). See [CONTRIBUTING](../../CONTRIBUTING.md#running-the-translation).
- `tests/test_normalize_strict.py` is the CI check: `bsdb normalize --strict` over every card fixture with the real glossary and no key must exit 0 with no unmapped terms. It runs in the normal pytest step.
