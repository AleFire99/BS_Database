# Changelog

All notable changes to this project are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.2.0] - 2026-12-08

### Added

- **web:** Restore the site on the v1.1.0 release database (#253)
- **web:** Add the browser deck store and TOML import/export (#254)
- **web:** Restyle the site to the BSS_app look (#255)
- **web:** Show legality badges, a format filter, and rename the site to BS Database (#256)
- **web:** Add the deck list and deck editor views (#257)
- **web:** Validate decks in the browser with CLI parity (#258)
- **web:** BS Database site with the BSS_app look and an in-browser deckbuilder (epic #246) (#259)

## [1.1.0] - 2026-12-08

### Added

- **schema:** Add the deck regulation and format legality model (schema 1.1.0) (#237)
- **normalize:** Add ban marks and card-text deck limits (normalized schema 1.5.0) (#238)
- **build:** Load deck regulations and legality with quality rules (#239)
- **deck:** Add bsdb deck validate and the TOML deck file format (#240)
- Deck construction rules and format legality (epic #229) (#242)

### Documentation

- **rules:** Write down the official deck-construction rules (#236)
- Document deck legality for consumers and update the layout (#241)

### Internal

- Remove the review browser site (web/, GitHub Pages) (#228)

## [1.0.0] - 2026-12-08

### Added

- **db:** Move block_icon from cards to printings (#204)
- **db:** Link the two faces of flip cards per number (#205)
- **images:** Add bsdb images check for a sample of image URLs (#211)
- **images:** Verified image links without local images (epic #13) (#213)
- **db:** Add the notices table with attribution and credits, schema 1.0.0 (#219)
- **release:** Add bsdb release make and verify for checksummed release assets (#220)
- **release:** Verifiable database releases with notices and schema 1.0.0 (epic #14) (#222)

### Changed

- **db:** Drop unused image columns and report dead image URLs (#212)

### Documentation

- Refresh the CLAUDE.md current state after v0.6.0 (#203)
- **adr:** Add ADR 0016 release assets, schema 1.0.0 and licensing (#218)
- Add the consumer guide for the released database (#221)

### Fixed

- **parser:** Split level-range prefixes like Lv1-2 off effect headers (#206)
- **ingest:** Honour the robots.txt Crawl-delay (#210)

## [0.6.0] - 2026-12-06

### Added

- **glossary:** Add the closed timings and card_classes glossaries (#165)
- **translate:** Add the term-protection layer around the translator (#166)
- **db:** Split the flavor provenance from the name and add card_class_en (#168)
- **normalize:** Fill timing, header and card class English from the glossaries (#173)
- **translate:** Resolve keyword spans with parameters (#174)
- **normalize:** Machine-translate effect text, flavor and conditions (#176)
- **build:** Report translation coverage and flag translation quality issues (#177)
- English effect text with term-protected machine translation (#181)
- **build:** Per-entity findings table from the quality rules (#191)
- **web:** Review browser skeleton with search, filters, table and grid (#192)
- **web:** Card detail view with findings, show original and report a problem (#194)
- **web:** Set view with number order, gaps and duplicates (#195)
- **web:** Review web browser for collaborators (#196)

### Data

- **glossary:** Add English for the bare keyword spans with at least 5 uses (#175)

### Documentation

- **adr:** Propose ADR 0012 for English text, term protection and provenance (#164)
- **adr:** Accept 0012 English text, term protection and provenance
- **translation:** Record the full-corpus translation run and its quality review (#178)
- Document the English effect text across the translation, build and schema docs (#180)
- **adr:** Add ADR 0013 static review browser on GitHub Pages (#189)
- Switch the contributing guide to the lean two-gate flow (#198)

### Internal

- **tools:** Add the MT placeholder spike script (#163)
- Bump actions/upload-artifact from 4 to 7 (#169)
- Bump ruff from 0.17.5 to 0.17.6 (#170)
- Bump ctranslate2 from 4.9.0 to 4.9.1 (#171)
- Bump typer from 0.29.2 to 0.29.3 (#179)
- **github:** Add the data-error issue form and the web area (#190)
- **pages:** Smoke test the review browser and deploy it to GitHub Pages (#193)

## [0.5.0] - 2026-11-22

### Added

- **glossary:** Add glossary CSVs with a validating loader (#98)
- **normalize:** Replace the legacy normalize with the normalize package (#99)
- **translate:** Add the translator with a deepl engine and a translation cache (#100)
- **normalize:** Translate names and families with a report and strict mode (#101)
- **translate:** Replace the deepl engine with the offline quickmt ja-en engine (#103)
- **glossary:** Curate families, keywords, rarities and prefixes from the full scrape (#105)
- **review:** Import english glossary names from the fandom wiki api (#110)
- **normalize:** Type products without a code from keywords in their name (#115)
- **normalize:** Normalization and translation of the full batspi data set (#117)
- **db:** Add schema.sql as the packaged database schema with smoke tests (#129)
- **build:** Build the SQLite database from normalized data (#134)
- **build:** Write schema_meta per ADR 0003 with a data version option (#135)
- **build:** Add quality rules and a build report to bsdb build (#139)
- **tools:** Add a parity report between the v0.1.0 database and the new build (#143)
- **build:** Store deck limit, plain reduction, overclock, flavor note and printing notes (#145)
- **build:** Build and validate the database from normalized data (epic #12) (#146)

### Changed

- Rename ja to jp and add ADR 0008 for normalization and translation (#97)

### Data

- **glossary:** Curate the terms found by the full re-parse (#114)

### Documentation

- **adr:** Accept 0008 normalization and translation design
- **adr:** Accept 0002, 0003, 0004 and 0005
- **adr:** Group card numbers into one card only when gameplay and text match (#127)
- **adr:** Make schema.sql the source of truth without migrations (#128)

### Fixed

- **parsers:** Parse every batspi page left over by the full scrape (#111)
- **parsers:** Split half-width joined families and clean keyword separators (#113)
- **parsers:** Read the remaining fandom name page shapes (#116)
- **parsers:** Stop the printings section at a nested heading or jump menu (#140)
- **parsers:** Split printing rows from the trailing rarity and keep link text (#149)

### Internal

- **build:** Build the database from the fixtures in CI (#141)
- Bump typer from 0.29.1 to 0.29.2 (#136)

## [0.4.0] - 2026-11-15

### Added

- **http:** Policy-compliant HTTP client with retries, robots.txt gate and request budget (#80)
- **parse:** Batspi discovery parsers for the index, set pages and promo list (#81)
- **parse:** Batspi card parser for identity and gameplay values (#82)
- **state:** SQLite ingestion state store and per-page state machine (#83)
- **cache:** Raw HTML cache with sidecar metadata and hybrid policy-gated lookup (#84)
- **parse:** Batspi card parser for effects, keywords, printings, credits and images (#85)
- **cli:** Bsdb scrape pipeline with cache, state tracking, resume and run report (#86)
- **scraper:** Polite, resumable, tested batspi ingestion pipeline (epic #10) (#87)

### Changed

- **ingest:** Target ingestion layout, move policy helpers, remove legacy scrapers (#75)

### Internal

- **commitlint:** Ignore the one legacy #83 subject that starts with an acronym
- **commitlint:** Allow subjects that start with an acronym
- **changelog:** Separate git-cliff releases with a blank line

## [0.3.0] - 2026-11-15

### Documentation

- **adr:** Add ADR 0002 storage technology (SQLite) (#43)
- **adr:** Add ADR 0003 naming conventions and schema versioning (#44)
- **data-model:** Add card field inventory per type and source (#45)
- **adr:** Add ADR 0004 card vs printing identity (#46)
- **data-model:** Add gameplay attributes to target schema (#47)
- **data-model:** Add effects, text, provenance and image model (#48)
- **data-model:** Consolidate target model, DDL draft, mapping and samples (#49)
- Domain and data-model design (epic #8) (#50)
- **sources:** Catalogue batspi.com URLs, products, eras and card text layout (#57)
- **sources:** Catalogue fandom wiki and official Bandai site with v1 verdicts (#58)
- **sources:** Add scraping and redistribution policy with ADR 0006 (#60)
- **sources:** Add field coverage matrix, gap list and resolve pending #9 rows (#62)
- **adr:** Add ADR 0007 source of truth per field and target data flow (#64)
- **adr:** Accept ADR 0006 and ADR 0007
- **sources:** Reflect accepted ADR 0006 in the policy
- Data source analysis (epic #9) (#65)
- Adopt milestones as release targets (#76)

### Internal

- **fixtures:** Add real batspi fixtures for all card types with manifest and budget (#61)
- Update uv-build requirement from <0.13,>=0.12.0 to >=0.12.0,<0.14 (#59)

## [0.2.0] - 2026-11-14

### Added

- **packaging:** Add src/bs_database package and bsdb entry point (#25)
- **config:** Add BSDB_ settings and logging setup (#33)
- **db:** Port normalization and DB loader into the package with golden tests (#34)
- **scraper:** Port scrapers into the package with offline HTML tests (#35)
- **cli:** Add bsdb scrape, normalize, build and images commands (#36)

### Changed

- Remove legacy code, untrack the DB and document the package layout (#37)

## [0.1.0] - 2026-11-14

### Documentation

- Document squash vs merge commit into dev and manual issue closing

### Internal

- Bootstrap governance, workflow and tooling (#15)
