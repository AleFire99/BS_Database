# Deck validation (`bsdb deck validate`)

Implements #234 of epic #229 on the deck model of [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md) (rules summary in [deck-construction.md](../rules/deck-construction.md)). It reads a deck file and checks it against a built database (schema 1.1.0 or newer), with no network access.

## Deck file

TOML with the format and a `[cards]` table from card number to copies:

```toml
format = "eternal"   # or "standard"

[cards]
"BS02-093" = 1
"BS52-TX01(A)" = 1   # a flip card face, counted with the other face
```

- Keys are card numbers as in `card_numbers.number` (surrounding whitespace is stripped, otherwise an exact match; quote keys that contain `-` or brackets).
- Counts are positive integers. A format other than `standard` or `eternal`, a missing `[cards]` table, bad TOML or a non-positive count is a file error.

## Checks

Copies are counted per `cards.deck_name_key`, so every number of one name and both faces of a flip card (ADR 0014) are one card. Flip cards: list each physical flip card once, by either face number; listing both faces counts two cards (the faces' counts are summed under the shared name). Limits and legality come from the `card_format_legality` view. Violations are reported in this order:

| Code | Meaning |
| --- | --- |
| `unknown_number` | A number is not in `card_numbers` (the other checks ignore it). |
| `too_few_cards` | Fewer cards than `deck_rules.min_cards` (40 for both formats). |
| `too_many_cards` | More cards than `deck_rules.max_cards`, when it is set (it is NULL today). |
| `banned` | A card whose limit is 0 in the format. |
| `not_in_format` | Standard only: a card with no letter block icon (and not banned). |
| `too_many_copies` | Copies of one name above its limit (the lowest limit among its cards; NULL means no limit). |
| `contract_kinds` | Eternal only: more than one distinct name among the Contract cards (`card_class_jp = '契約'`). |

```mermaid
flowchart TD
    file["Deck file (TOML)"] --> load["Load: format, counts"]
    load -->|bad file| e2["Exit 2"]
    load --> view{"DB has card_format_legality?"}
    view -->|no| e2
    view -->|yes| resolve["Resolve numbers to name keys and legality"]
    resolve --> unknown["unknown_number"]
    resolve --> size["too_few_cards / too_many_cards"]
    resolve --> ban["banned / not_in_format"]
    resolve --> copies["too_many_copies"]
    resolve --> contract["contract_kinds (Eternal)"]
    unknown --> report
    size --> report
    ban --> report
    copies --> report
    contract --> report["Text report and optional JSON"]
    report -->|no violation| e0["Exit 0"]
    report -->|violations| e1["Exit 1"]
```

## Command

`bsdb deck validate FILE [--db PATH] [--json PATH]`; `--db` defaults to `BSDB_DB_PATH`.

| Exit | Meaning |
| --- | --- |
| 0 | The deck is legal. |
| 1 | The deck breaks at least one rule. |
| 2 | The deck file is bad, or the database is missing, unreadable or older than schema 1.1.0. |

`--json` writes `{deck, format, total, legal, violations: [{code, message, numbers}]}` (also when the deck is illegal).

## Limits

Standard legality is the approximation of the view (a letter icon on any printing, [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md)); the Standard rotation and pair bans are not modelled. Core and Soul Core preparation are not checked.
