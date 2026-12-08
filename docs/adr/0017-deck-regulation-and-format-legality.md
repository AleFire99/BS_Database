# 0017. Deck regulation and format legality

- Status: Accepted (owner, 2026-12-08)
- Date: 2026-12-08

## Context

Deckbuilding features (epic [#229](https://github.com/AleFire99/BS_Database/issues/229)) need to know, per card, whether it can be played in a format and how many copies a deck may hold. The rules are written down in [deck-construction.md](../rules/deck-construction.md): two formats (Standard, Eternal), 40 or more cards, three copies by default counted per card name, a banned and restricted list, card-text overrides, and a Standard rule tied to the newest printing. The database has only `cards.deck_limit` and `cards.type_mark_jp`, which do not model formats or bans. Releases follow SemVer ([ADR 0016](0016-release-versioning-and-licensing.md)); `schema.sql` is the source with no migrations ([ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md)).

## Decision drivers

- One source only: scraping the official site is out ([ADR 0006](0006-scraping-and-redistribution-policy.md)).
- Additive change, so consumers of 1.0.0 keep working.
- Flip cards are one card in a deck although they are two `cards` rows ([ADR 0014](0014-flip-card-faces-linked-per-number.md)).
- 612 products have no release date, so "newest printing" cannot be computed from dates.

## Options considered

1. Scrape the official ban list: rejected by ADR 0006.
2. Only a per-card limit column: cannot express formats or bans.
3. Keep the ban list history: more data, no consumer need now.
4. Regulation table plus a derived view (chosen).

## Decision

Schema 1.1.0 (`user_version` 10100), additive:

- `formats` (`standard`, `eternal`) and `deck_rules` (`min_cards` 40, `max_cards` NULL, `default_copies` 3 for both), seeded in `schema.sql`.
- `cards.deck_name_key`: the name copies are counted under. It is `name_jp`; both faces of a flip card get the combined `<front name_jp>／<back name_jp>` (fullwidth slash U+FF0F), filled by the builder from `card_faces`.
- `card_regulations (deck_name_key, format_id, status, max_copies, source, as_of)`, unique per key, format and source. `status` is `banned`, `limited` or `unlimited`; `max_copies` is 0, n or NULL. The batspi type-line marks are the only regulation source (`type_mark`; limits in card text are `card_text`). There is one list for both formats. `as_of` is the crawl date. The table is filled in #233.
- View `card_format_legality (card_id, format_code, legal, max_copies)`: `type_mark` beats `card_text`; banned gives `legal` 0 and `max_copies` 0; otherwise `max_copies` is the regulation value (NULL = unlimited) or `deck_rules.default_copies`. Standard also requires a printing of one of the card's numbers with a letter block icon.
- Approximation: the rule is "newest printing". Letter block icons exist only since 2026, so any letter-icon printing belongs to the newest era; this avoids release dates, which 612 products lack.
- `cards.deck_limit` and `cards.type_mark_jp` stay.

## Consequences

- Consumers get legality with one query; 1.1.0 is a minor release.
- The Standard check can wrongly accept a card whose newest printing is not a letter-icon one but which also has one; reprint-era data would refine it.
- The ban list is a snapshot (`as_of`), with no history, and depends on the batspi marks being current.
- Contract cards and the flip-name count are deck validation checks ([#234](https://github.com/AleFire99/BS_Database/issues/234)), not schema.

## Links

- Issue: [#231](https://github.com/AleFire99/BS_Database/issues/231); epic [#229](https://github.com/AleFire99/BS_Database/issues/229)
- [deck-construction.md](../rules/deck-construction.md)
