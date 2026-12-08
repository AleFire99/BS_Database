# Target schema

This is the design document for the new normalized schema. It is extended by [#30](https://github.com/AleFire99/BS_Database/issues/30) (gameplay attributes), [#31](https://github.com/AleFire99/BS_Database/issues/31) (effects, i18n, provenance, images) and [#32](https://github.com/AleFire99/BS_Database/issues/32). It is **not** the build source: the DDL is `src/bs_database/schema.sql` ([ADR 0011](../adr/0011-schema-sql-source-of-truth-without-migrations.md), [#119](https://github.com/AleFire99/BS_Database/issues/119)); this document is the design and the column reference. Naming follows [ADR 0003](../adr/0003-naming-and-schema-versioning.md). Items marked "pending #9" depend on the source analysis ([#9](https://github.com/AleFire99/BS_Database/issues/9)). The record shape that `bsdb normalize` emits for these tables is in [normalization.md](../architecture/normalization.md) ([#93](https://github.com/AleFire99/BS_Database/issues/93)); how `bsdb build` fills them, with its rules and the data that has no column yet, is in [build.md](../architecture/build.md) ([#120](https://github.com/AleFire99/BS_Database/issues/120)).

## Overview

The model has 41 tables and 1 view: 39 entities connected by foreign keys plus the single-row `schema_meta` ([ADR 0003](../adr/0003-naming-and-schema-versioning.md)) and the `notices` table (schema 1.0.0, [#215](https://github.com/AleFire99/BS_Database/issues/215), [ADR 0016](../adr/0016-release-versioning-and-licensing.md)). Schema 1.1.0 adds `formats`, `deck_rules`, `card_regulations`, `cards.deck_name_key` and the view `card_format_legality` ([#231](https://github.com/AleFire99/BS_Database/issues/231), [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md); see [Deck regulation](#deck-regulation)). The two diagrams below are the whole-model view; the sections after them describe each area in detail with column tables.

### Complete ER diagram

Key columns only (PK, FK, UK). Every relationship of the area diagrams is drawn here. The translation foreign keys (`en_source_id`, `en_status_id`) are shown on each table that has them; `family_aliases` has `translation_source_id` only. `schema_meta` and `notices` have no relationships.

```mermaid
erDiagram
    card_types ||--o{ cards : "classifies"
    cards ||--|{ card_numbers : "has"
    card_numbers ||--o| card_faces : "front of"
    card_numbers ||--o| card_faces : "back of"
    formats ||--|| deck_rules : "has"
    formats ||--o{ card_regulations : "limits"
    card_numbers ||--|{ printings : "printed as"
    products ||--o{ printings : "contains"
    product_types ||--o{ products : "classifies"
    rarities |o--o{ printings : "rates"
    variants ||--o{ printings : "finishes"
    cards ||--o{ card_colors : "has"
    colors ||--o{ card_colors : "used in"
    cards ||--o{ card_symbols : "has"
    cards ||--o{ card_reductions : "has"
    symbols ||--o{ card_symbols : "used in"
    symbols ||--o{ card_reductions : "used in"
    colors |o--o{ symbols : "colours"
    cards ||--o{ card_levels : "has"
    cards ||--o{ card_credits : "credited"
    cards ||--o{ card_families : "has"
    families ||--o{ card_families : "used in"
    families ||--o{ family_aliases : "known as"
    cards ||--o| brave_details : "extends"
    cards ||--o| ultimate_details : "extends"
    cards ||--o{ card_effects : "has"
    effect_kinds ||--o{ card_effects : "classifies"
    card_effects ||--o{ card_effect_levels : "applies at"
    card_levels ||--o{ card_effect_levels : "activates"
    card_effects ||--o{ card_effect_keywords : "uses"
    keywords ||--o{ card_effect_keywords : "used in"
    translation_sources |o--o{ cards : "sourced"
    translation_statuses ||--o{ cards : "states"
    translation_sources |o--o{ card_effects : "sourced"
    translation_statuses ||--o{ card_effects : "states"
    translation_sources |o--o{ families : "sourced"
    translation_statuses ||--o{ families : "states"
    translation_sources ||--o{ family_aliases : "sourced"
    translation_sources |o--o{ products : "sourced"
    translation_statuses ||--o{ products : "states"
    translation_sources |o--o{ brave_details : "sourced"
    translation_statuses ||--o{ brave_details : "states"
    translation_sources |o--o{ ultimate_details : "sourced"
    translation_statuses ||--o{ ultimate_details : "states"
    sources ||--o{ source_pages : "serves"
    cards ||--o{ card_source_pages : "built from"
    source_pages ||--o{ card_source_pages : "feeds"
    products ||--o{ product_source_pages : "built from"
    source_pages ||--o{ product_source_pages : "feeds"
    quality_rules ||--o{ findings : "raised by"
    cards |o--o{ findings : "about"
    printings ||--o{ printing_images : "shown by"
    image_sizes ||--o{ printing_images : "sizes"

    cards {
        integer id PK
        integer card_type_id FK
        integer en_source_id FK
        integer en_status_id FK
    }
    card_types {
        integer id PK
        text code UK
    }
    card_numbers {
        integer id PK
        text number UK
        integer card_id FK
    }
    card_faces {
        integer id PK
        integer front_number_id FK
        integer back_number_id FK
    }
    printings {
        integer id PK
        integer card_number_id FK
        integer product_id FK
        integer variant_id FK
        integer rarity_id FK
    }
    products {
        integer id PK
        text code UK
        integer product_type_id FK
        integer en_source_id FK
        integer en_status_id FK
    }
    product_types {
        integer id PK
        text code UK
    }
    rarities {
        integer id PK
        text code UK
    }
    variants {
        integer id PK
        text code UK
    }
    colors {
        integer id PK
        text code UK
    }
    card_colors {
        integer card_id PK, FK
        integer color_id PK, FK
    }
    symbols {
        integer id PK
        text code UK
        integer color_id FK
    }
    card_symbols {
        integer card_id PK, FK
        integer symbol_id PK, FK
    }
    card_reductions {
        integer card_id PK, FK
        integer symbol_id PK, FK
    }
    card_levels {
        integer id PK
        integer card_id FK
    }
    card_credits {
        integer id PK
        integer card_id FK
        integer position
    }
    families {
        integer id PK
        text code UK
        text name_jp UK
        integer en_source_id FK
        integer en_status_id FK
    }
    family_aliases {
        integer id PK
        integer family_id FK
        integer translation_source_id FK
    }
    card_families {
        integer card_id PK, FK
        integer family_id PK, FK
    }
    brave_details {
        integer card_id PK, FK
        integer en_source_id FK
        integer en_status_id FK
    }
    ultimate_details {
        integer card_id PK, FK
        integer en_source_id FK
        integer en_status_id FK
    }
    card_effects {
        integer id PK
        integer card_id FK
        integer effect_kind_id FK
        integer en_source_id FK
        integer en_status_id FK
    }
    effect_kinds {
        integer id PK
        text code UK
    }
    card_effect_levels {
        integer card_effect_id PK, FK
        integer card_level_id PK, FK
    }
    keywords {
        integer id PK
        text code UK
    }
    card_effect_keywords {
        integer card_effect_id PK, FK
        integer keyword_id PK, FK
    }
    translation_sources {
        integer id PK
        text code UK
    }
    translation_statuses {
        integer id PK
        text code UK
    }
    sources {
        integer id PK
        text code UK
    }
    source_pages {
        integer id PK
        integer source_id FK
        text url UK
    }
    card_source_pages {
        integer card_id PK, FK
        integer source_page_id PK, FK
    }
    product_source_pages {
        integer product_id PK, FK
        integer source_page_id PK, FK
    }
    image_sizes {
        integer id PK
        text code UK
    }
    printing_images {
        integer id PK
        integer printing_id FK
        integer image_size_id FK
        integer position
    }
    quality_rules {
        text id PK
        text severity
    }
    findings {
        integer id PK
        text rule_id FK
        integer card_id FK
    }
    schema_meta {
        integer id PK
    }
    notices {
        integer id PK
        text kind UK
    }
    formats {
        integer id PK
        text code UK
    }
    deck_rules {
        integer format_id PK, FK
    }
    card_regulations {
        integer id PK
        text deck_name_key UK
        integer format_id FK, UK
        text source UK
    }
```

### Domain class diagram

The domain view, not the table view. The five card types are one row each in `card_types`; their specific data lives in `card_levels`, `card_effects` and, for Brave and Ultimate, in the side tables `brave_details` and `ultimate_details`. The specialisation arrows therefore show domain concepts, not subclass tables: there is no table per type. Attribute lists are abridged.

```mermaid
classDiagram
    class Card {
        name_jp
        name_en
        cost
        flavor_text_jp
    }
    class CardNumber {
        number
    }
    class Printing {
        illustrator
    }
    class Product {
        code
        name_jp
        release_date
        series
    }
    class Level {
        level
        cores
        battle_points
    }
    class Effect {
        position
        kind
        timing_jp
        text_jp
    }
    class Family {
        name_jp
        name_en
    }
    class Spirit
    class Nexus
    class Magic
    class Brave {
        fusion_condition_jp
        fusion_bp_bonus
    }
    class Ultimate {
        summon_condition_jp
    }

    Card <|-- Spirit : card_types.code = spirit
    Card <|-- Nexus : nexus
    Card <|-- Magic : magic
    Card <|-- Brave : brave, brave_details
    Card <|-- Ultimate : ultimate, ultimate_details
    Card "1" --> "1..*" CardNumber : numbered
    CardNumber "1" --> "1..*" Printing : printed as
    Product "1" --> "0..*" Printing : contains
    Card "1" --> "0..*" Level : card_levels
    Card "1" --> "0..*" Effect : card_effects
    Effect "0..*" --> "0..*" Level : applies at
    Card "0..*" --> "0..*" Family : card_families
```

## Identity

Card versus printing identity, as decided in [ADR 0004](../adr/0004-card-printing-identity.md): a **card** is the gameplay identity, a **card number** (`BS72-069`) belongs to exactly one card, and a **printing** is one number in one product and variant.

```mermaid
erDiagram
    cards ||--|{ card_numbers : "has"
    card_numbers ||--o| card_faces : "front of"
    card_numbers ||--o| card_faces : "back of"
    card_numbers ||--|{ printings : "printed as"
    products ||--o{ printings : "contains"
    product_types ||--o{ products : "classifies"
    rarities |o--o{ printings : "rates"
    variants ||--o{ printings : "finishes"

    cards {
        integer id PK
        text name_jp
        text name_en
        integer deck_limit
        integer reduction_plain
        integer overclock_count_min
        integer overclock_bp_bonus
        text overclock_condition_jp
        text flavor_note_jp
    }
    card_numbers {
        integer id PK
        text number UK
        integer card_id FK
    }
    card_faces {
        integer id PK
        integer front_number_id FK
        integer back_number_id FK
    }
    printings {
        integer id PK
        integer card_number_id FK
        integer product_id FK
        integer variant_id FK
        integer rarity_id FK
        text block_icon
        text illustrator
        text detail_jp
        text note_jp
    }
    products {
        integer id PK
        text code UK
        text name_jp
        text name_en
        integer product_type_id FK
        text release_date
        text series
    }
    product_types {
        integer id PK
        text code UK
        text name
    }
    rarities {
        integer id PK
        text code UK
        text name
        integer sort_order
    }
    variants {
        integer id PK
        text code UK
        text name
    }
```

### cards

The gameplay identity: one row per distinct card. Gameplay columns (type, cost) and the related tables (colors, symbols, families, levels) are described in [Gameplay attributes](#gameplay-attributes); effects, text and translation columns are in [Effects and keywords](#effects-and-keywords) and [Multilingual text](#multilingual-text).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | Surrogate key. |
| `name_jp` | TEXT | NOT NULL | Japanese card name (batspi page title). |
| `deck_name_key` | TEXT | indexed | Schema 1.1.0 ([ADR 0017](../adr/0017-deck-regulation-and-format-legality.md)): the name copies are counted under in a deck. `name_jp`, or for both faces of a flip card the combined `<front name_jp>／<back name_jp>` (U+FF0F). |
| `name_en` | TEXT | | English name; NULL until translated. Source and status in `en_source_id` and `en_status_id` below; see [Multilingual text](#multilingual-text). |
| `flavor_text_jp` | TEXT | | Flavor text as printed (`フレーバーテキスト：` in the `<pre>`). NULL when the card has none (the Magic fixture has none). On the card, not the printing. Flavor is part of the card identity key, so it never varies inside a card ([ADR 0004 amendment](../adr/0004-card-printing-identity.md#amendment-2026-11-21-63), #63). |
| `flavor_text_en` | TEXT | | English flavor text; NULL until translated. Source and status in `flavor_en_source_id` and `flavor_en_status_id`. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `name_en` only; NULL while there is no English name. |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Translation status of `name_en` only; defaults to `pending`. A card with a name but no flavor text is not `pending` here; read the flavor pair for the flavor. |
| `flavor_en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `flavor_text_en`; NULL while there is no English flavor text ([ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md)). |
| `flavor_en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Translation status of `flavor_text_en`; defaults to `pending`. |
| `card_class_jp` | TEXT | | Class printed before the type (`契約`, `トークン`), literal Japanese ([ADR 0010](../adr/0010-parsed-schema-type-marks-levels-symbols-credits.md)). NULL when absent. |
| `card_class_en` | TEXT | | English class (`Contract`, `Token`), filled from the `card_classes` glossary by normalize; plain text with no provenance column, as it is curated (`manual`, `reviewed`, ADR 0012 decision 8). NULL when absent. |
| `type_mark_jp` | TEXT | | Mark printed after the type (`(禁止カード)`, `(光)`, `(闇)`), literal Japanese (ADR 0010). NULL when absent. |
| `deck_limit` | INTEGER | CHECK `>= 1` | Maximum copies in a deck when the card states one (`1`, `20`). NULL when absent. |
| `reduction_plain` | INTEGER | CHECK `>= 0` | Plain (colourless) cost reduction; NULL when the card has none. The coloured parts are in `card_reductions`. |
| `overclock_count_min` | INTEGER | CHECK `>= 1` | Overclock: minimum count. Set together with `overclock_bp_bonus` (table CHECK `ck_cards_overclock_pair`). Not ultimate-only. |
| `overclock_bp_bonus` | INTEGER | CHECK `>= 0` | Overclock: BP bonus. NULL when the card has no overclock. |
| `overclock_condition_jp` | TEXT | | Overclock condition text, literal Japanese. NULL when absent. |
| `flavor_note_jp` | TEXT | | Note printed with the flavor text. NULL when absent. |

Several numbers share one card only when gameplay, text and flavor are identical ([ADR 0004 amendment](../adr/0004-card-printing-identity.md#amendment-2026-11-21-63), proposed, #63). The loader ([#120](https://github.com/AleFire99/BS_Database/issues/120)) groups number entries by a hash of the canonical JSON of:

- `name_jp`
- card type, class, mark, deck limit
- cost, reduction, colors, symbols, families
- levels: cores, BP, condition, note
- fusion bonus, overclock
- effects: position, levels, header, text
- the conditions
- flavor and flavor note

English names, credits and images are not in the key: they are printing data. So `cards.name_jp` is **not unique**; `card_numbers.number` is the stable lookup. Flip faces are linked per number in `card_faces` ([ADR 0014](../adr/0014-flip-card-faces-linked-per-number.md)). Links between remakes of the same card ([#126](https://github.com/AleFire99/BS_Database/issues/126)) are out of scope.

Worked example, ゴラドン (`BS01-001`, `BSC22-001`): only the BP differs, so there are two cards.

| cards.id | name_jp | card_numbers.number |
| --- | --- | --- |
| 1 | ゴラドン | BS01-001 |
| 2 | ゴラドン | BSC22-001 |

Row ids are illustrative. 焔竜翼人マ・ドー gives two cards: `P001` and `EX001` are equal and share one card, `P20-19` adds the family 起幻 and an effect.

### card_numbers

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `number` | TEXT | NOT NULL, UNIQUE | Printed number, e.g. `BS72-069`. Promo number format pending #9. |
| `card_id` | INTEGER | NOT NULL, FOREIGN KEY to `cards.id` | A number belongs to exactly one card; a card can have several numbers. |

### card_faces

Added by [#125](https://github.com/AleFire99/BS_Database/issues/125) ([ADR 0014](../adr/0014-flip-card-faces-linked-per-number.md)). A flip card prints two faces with numbers `X(A)` and `X(B)`; each face is its own card (ADR 0004 amendment). One row links the two numbers of a pair. The link is per number, not per card: a reprint with the same front and another back (`BS53-TX01(A)` and `BS56-TX03(A)` share one card) has two rows with two different back cards.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `front_number_id` | INTEGER | NOT NULL, UNIQUE, FOREIGN KEY to `card_numbers.id` | The `X(A)` number. |
| `back_number_id` | INTEGER | NOT NULL, UNIQUE, FOREIGN KEY to `card_numbers.id` | The `X(B)` number. Different from the front. |

### printings

One physical printing of a number in a product.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `card_number_id` | INTEGER | NOT NULL, FOREIGN KEY to `card_numbers.id` | |
| `product_id` | INTEGER | NOT NULL, FOREIGN KEY to `products.id` | |
| `variant_id` | INTEGER | NOT NULL, FOREIGN KEY to `variants.id` | Defaults to the `normal` variant; NOT NULL because SQLite treats NULLs as distinct in UNIQUE. |
| `rarity_id` | INTEGER | FOREIGN KEY to `rarities.id` | Nullable: distribution entries on batspi show no rarity (pending #9). |
| `block_icon` | TEXT | | Block icon of the printing (`12`, `A`, ...), literal as printed on the page; NULL when absent (older entries, distributions). It varies per printing, not per card ([#131](https://github.com/AleFire99/BS_Database/issues/131), schema 0.4.0). Merged duplicate rows keep the first non-null icon. |
| `illustrator` | TEXT | | Plain text for now; normalised later if needed. |
| `detail_jp` | TEXT | | Detail text of the printing row on the page, literal Japanese. NULL when absent. Merged duplicate rows keep their distinct values joined with a newline. |
| `note_jp` | TEXT | | Note of the printing row, literal Japanese. NULL when absent; merged like `detail_jp`. |

Table constraint: `UNIQUE (card_number_id, product_id, variant_id)`. Images are not a column of `printings`: they are rows of [printing_images](#printing_images).

### products

Anything a card is released in. A booster set is a product; there is no separate `sets` table.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | UNIQUE | e.g. `BS72`; NULL for distributions without a code (SQLite allows several NULLs). |
| `name_jp` | TEXT | NOT NULL | e.g. `第1章：廻帰再醒`. |
| `name_en` | TEXT | | |
| `product_type_id` | INTEGER | NOT NULL, FOREIGN KEY to `product_types.id` | |
| `release_date` | TEXT | | ISO-8601 date; NULL when the source gives none. |
| `series` | TEXT | | Chapter or saga grouping (`契約編：環`), a plain column, no table. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `name_en`; NULL while untranslated. |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Translation status of `name_en`; defaults to `pending`. |

### product_types

Lookup, following the lookup convention of ADR 0003: `code` plus one English `name`, no Japanese name column.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | Planned: `booster`, `starter`, `promo`, `magazine`, `collab`, `other`. Final list pending #9. |
| `name` | TEXT | NOT NULL | English display name. |

### rarities

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `C` and `R` seen in batspi `<C>`, `<R>`; other codes and the full scale are pending #9. |
| `name` | TEXT | NOT NULL | English display name, e.g. `Common`, `Rare`. |
| `sort_order` | INTEGER | NOT NULL | Display order from common to rare. |

### variants

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | Planned: `normal`, `secret`, `full_art`, `promo_art`, parallel. The full list is pending #9. |
| `name` | TEXT | NOT NULL | English display name, e.g. `Full art`. The source text `フルアート版` is mapped to `full_art` by the loader. |

## Gameplay attributes

Added by [#30](https://github.com/AleFire99/BS_Database/issues/30). Gameplay attributes are identical across printings of a card (a reprint keeps its number and text; only rarity and art change, see ADR 0004; numbers with different values are separate cards, see the [amendment](../adr/0004-card-printing-identity.md#amendment-2026-11-21-63)), so they hang off `cards`, never off `card_numbers` or `printings`. Effects, keywords and alternate costs such as `【ミラージュ：コスト2(1)】` belong to [#31](https://github.com/AleFire99/BS_Database/issues/31) and are modelled in [Effects and keywords](#effects-and-keywords), not here.

Lookup tables (`card_types`, `colors`, `symbols`, `rarities`, `variants`, `product_types`) carry a stable `code` and one English `name`. They have **no Japanese name column**: the Japanese source text is translated to a `code` by the normalization stage ([#11](https://github.com/AleFire99/BS_Database/issues/11), [ADR 0008](../adr/0008-normalization-and-translation.md)), see [JP source to code](#jp-source-to-code). Data entities (`cards`, `families`, `products`) keep `name_jp` so a bad machine translation can be redone.

```mermaid
erDiagram
    card_types ||--o{ cards : "classifies"
    cards ||--o{ card_colors : "has"
    colors ||--o{ card_colors : "used in"
    cards ||--o{ card_symbols : "has"
    cards ||--o{ card_reductions : "has"
    symbols ||--o{ card_symbols : "used in"
    symbols ||--o{ card_reductions : "used in"
    colors |o--o{ symbols : "colours"
    cards ||--o{ card_levels : "has"
    cards ||--o{ card_credits : "credited"
    cards ||--o{ card_families : "has"
    families ||--o{ card_families : "used in"
    families ||--o{ family_aliases : "known as"
    cards ||--o| brave_details : "extends"
    cards ||--o| ultimate_details : "extends"

    cards {
        integer id PK
        integer card_type_id FK
        integer cost
        text name_jp
        text name_en
        text card_class_jp
        text card_class_en
        text type_mark_jp
    }
    card_types {
        integer id PK
        text code UK
        text name
    }
    colors {
        integer id PK
        text code UK
        text name
    }
    card_colors {
        integer card_id PK
        integer color_id PK
    }
    symbols {
        integer id PK
        text code UK
        text name
        integer color_id FK
    }
    card_symbols {
        integer card_id PK
        integer symbol_id PK
        integer count
        text variant_jp
        text color_jp
    }
    card_reductions {
        integer card_id PK
        integer symbol_id PK
        integer count
    }
    card_levels {
        integer id PK
        integer card_id FK
        integer level
        integer cores
        integer battle_points
        text count_condition_jp
        text note_jp
    }
    card_credits {
        integer id PK
        integer card_id FK
        integer position
        text role_jp
        text name
        text note
    }
    families {
        integer id PK
        text code UK
        text name_jp UK
        text name_en
    }
    family_aliases {
        integer id PK
        integer family_id FK
        text alias
        text lang
        integer translation_source_id FK
    }
    card_families {
        integer card_id PK
        integer family_id PK
    }
    brave_details {
        integer card_id PK, FK
        text fusion_condition_jp
        text fusion_condition_en
        integer fusion_bp_bonus
    }
    ultimate_details {
        integer card_id PK, FK
        text summon_condition_jp
        text summon_condition_en
    }
```

### cards (gameplay columns)

Columns added by #30 to the identity table above (`name_jp` and `name_en` are already described there).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_type_id` | INTEGER | NOT NULL, FOREIGN KEY to `card_types.id` | Type from `<pre>` line 1. |
| `cost` | INTEGER | NOT NULL, CHECK `cost` >= 0 | Number before the parentheses on the cost line (`4` in `4(赤2神1)`). Legacy range 0 to 12. |

### card_types

Lookup.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `spirit`, `nexus`, `magic`, `brave`, `ultimate`. A new type needs no schema change. |
| `name` | TEXT | NOT NULL | English display name, e.g. `Spirit`. |

### colors

Lookup. Colours are the six game colours; the god symbol is not a colour.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `red`, `purple`, `green`, `white`, `yellow`, `blue`. White is included (it is missing from the legacy `colors` table). |
| `name` | TEXT | NOT NULL | English display name. |

### card_colors

Pure junction table. One row per colour of a card; a six-colour card has six rows and there is no "multicolour" pseudo-colour. The colour comes from segment 2 of the cost line in the Japanese text (`赤`, or several colours), never from translated text.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | Part of the composite PRIMARY KEY. |
| `color_id` | INTEGER | FOREIGN KEY to `colors.id` | Part of the composite PRIMARY KEY. |

How several colours are separated in segment 2 is pending #9 (only single-colour fixtures exist).

### symbols

Lookup. Symbols are distinct from colours: a symbol is an icon printed on a card or used to reduce a cost, and the god symbol 神 is a symbol without a colour (same idea as BSS_app `Symbols(ColorID)`).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `red`, `purple`, `green`, `white`, `yellow`, `blue`, `god`. |
| `name` | TEXT | NOT NULL | English display name. |
| `color_id` | INTEGER | FOREIGN KEY to `colors.id` | NULL for `god`. |

### card_symbols

Pure junction table. Symbols printed on the card, from the `シンボル：` line. Magic cards have no such line and therefore no rows.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | Part of the composite PRIMARY KEY. |
| `symbol_id` | INTEGER | FOREIGN KEY to `symbols.id` | Part of the composite PRIMARY KEY. |
| `count` | INTEGER | NOT NULL, CHECK `count` >= 1 | Double symbols use a count. The format of multi-symbol lines is pending #9. |
| `variant_jp` | TEXT | | Symbol variant as printed (`EX白`), literal Japanese (ADR 0010). NULL when plain. |
| `color_jp` | TEXT | | Colour qualifier as printed (`神(青)`), literal Japanese (ADR 0010). NULL when absent. |

### card_reductions

Pure junction table. Cost reduction symbols, from the parentheses in the cost line. It is keyed by **symbol**, not by colour as in BSS_app `CardReductions(ColorID)`, because reductions can include the god symbol 神 (see [ADR 0003](../adr/0003-naming-and-schema-versioning.md)).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | Part of the composite PRIMARY KEY. |
| `symbol_id` | INTEGER | FOREIGN KEY to `symbols.id` | Part of the composite PRIMARY KEY. |
| `count` | INTEGER | NOT NULL, CHECK `count` >= 1 | Number of symbols that can be used. |

`4(赤2神1)` gives two rows (red 2, god 1). A plain number such as `(2)` means N symbols of the card's own colour; the loader resolves it. The rule for multicolour cards is pending #9. A `(0)` reduction gives no row.

### card_levels

Per-level rows. Hangs off the card, not the printing.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | Referenced by [card_effect_levels](#card_effect_levels). |
| `card_id` | INTEGER | NOT NULL, FOREIGN KEY to `cards.id` | |
| `level` | INTEGER | NOT NULL, CHECK `level` >= 1 | Flagged in review as a column name (ADR 0003); legal unquoted in SQLite. |
| `cores` | INTEGER | CHECK `cores` >= 0 | Cores needed on the card to reach this level (the `<n>` in `<3>Lv2`). NULL when the level is conditional (`<C2>Lv2`), see `count_condition_jp` (ADR 0010). |
| `battle_points` | INTEGER | CHECK `battle_points` >= 0 | NULL when the level has no BP (Nexus). |
| `count_condition_jp` | TEXT | | Core-count condition as printed (`C2`), literal Japanese (ADR 0010). NULL when the count is a plain number. |
| `note_jp` | TEXT | | Note after the level (`真界放`, `X0000`), literal Japanese (ADR 0010). NULL when absent. |

Table constraint: `UNIQUE (card_id, level)`. Magic has no level line and therefore no rows. Legacy data shows Spirit levels 1 to 4, Brave exactly one row at level 1 and Ultimate levels 3 to 6 (see [field-inventory.md](field-inventory.md)); the Brave and Ultimate line formats are pending #9.

### families

Family (系統) tags. The Japanese text is the identity; the English name is the preferred display name.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | UNIQUE | Stable slug of the preferred English name; NULL until assigned (SQLite allows several NULLs). |
| `name_jp` | TEXT | NOT NULL, UNIQUE | e.g. `眷属`, `武迅`. |
| `name_en` | TEXT | | Preferred English name, e.g. `Reptile Beast` for `爬獣`. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `name_en`; NULL while untranslated. |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Translation status of `name_en`; defaults to `pending`. |

### family_aliases

Other names for a family, so a machine translation can be mapped back to the preferred name.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `family_id` | INTEGER | NOT NULL, FOREIGN KEY to `families.id` | |
| `alias` | TEXT | NOT NULL | |
| `lang` | TEXT | NOT NULL, CHECK `lang` IN (`jp`, `en`) | Internal language code (closed list: `jp`, `en`). Language codes are the one allowed CHECK-list exception to the lookup rule of [ADR 0003](../adr/0003-naming-and-schema-versioning.md). |
| `translation_source_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_sources.id` | Where the alias comes from: `machine`, `fandom`, `manual` or `batspi`. |

Table constraint: `UNIQUE (family_id, alias, lang)`. Seeded from the 41 `MT = preferred EN` pairs in `data/glossary/family_legacy_en.csv` (copied from the legacy `data/family_mapping.txt`; source `machine`; for example `Rebirth = Reptile Beast`: the alias `Rebirth` points to the family whose preferred name is `Reptile Beast`) and from the machine-translated names in the legacy `families` table.

### card_families

Pure junction table. Order of the families on the card is not significant.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | Part of the composite PRIMARY KEY. |
| `family_id` | INTEGER | FOREIGN KEY to `families.id` | Part of the composite PRIMARY KEY. |

Families are segment 3 of the cost line, separated by `・`. Magic and Nexus cards often have none, but the fixtures show a family on each (`武迅`, `皇獣`).

### brave_details

1:1 side table for Brave cards only. Text first (Gate A). `bsdb build` fills it for every Brave card from the normalized `text` and `gameplay` records ([ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md) decision 7).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | PRIMARY KEY, FOREIGN KEY to `cards.id` | The card must have type `brave`. |
| `fusion_condition_jp` | TEXT | | Fusion conditions as printed, one per line (the items joined with a line break). NULL when there are none. |
| `fusion_condition_en` | TEXT | | English of the fusion conditions, the items joined with a line break like the Japanese ones. NULL when any item is `failed` or `pending`, or there are no conditions. |
| `fusion_bp_bonus` | INTEGER | | NULL when absent. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `fusion_condition_en` (`machine` when every item is machine translated); NULL while untranslated. |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Status of `fusion_condition_en`; defaults to `pending`; `machine` only if every item is `machine`. |

### ultimate_details

1:1 side table for Ultimate cards only. Text first, loaded like `brave_details`. The Ultimate level rows stay in `card_levels` (they start at 3).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | PRIMARY KEY, FOREIGN KEY to `cards.id` | The card must have type `ultimate`. |
| `summon_condition_jp` | TEXT | | Summon condition as printed. |
| `summon_condition_en` | TEXT | | English of the summon condition; NULL while `failed` or `pending`. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `summon_condition_en`; NULL while untranslated. |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Status of `summon_condition_en`; defaults to `pending`. |

Side tables instead of nullable columns on `cards`: `cards` stays free of type-specific NULL columns, and a new type with its own attributes (for example a 創界神ネクサス) adds a side table without touching `cards`. The cost is one extra join for those types.

### Worked examples

The `<pre>` lines come from the fixtures in `tests/fixtures/html/`. Ids are illustrative.

#### Spirit (`card_spirit.html`)

```text
スピリット
4(赤2神1)/赤/眷属・武迅
<1>Lv1 3000 <3>Lv2 7000
...
シンボル：赤
```

| Line | Target rows |
| --- | --- |
| `スピリット` | `cards.card_type_id` -> `card_types.code = spirit` |
| `4(赤2神1)` | `cards.cost = 4`; `card_reductions`: (red, 2) and (god, 1) |
| `/赤/` | `card_colors`: red |
| `眷属・武迅` | `families` `眷属` and `武迅`; two `card_families` rows |
| `<1>Lv1 3000` | `card_levels`: level 1, cores 1, battle_points 3000 |
| `<3>Lv2 7000` | `card_levels`: level 2, cores 3, battle_points 7000 |
| `シンボル：赤` | `card_symbols`: (red, 1) |

#### Nexus (`card_nexus.html`)

```text
ネクサス
3(2)/赤/皇獣
<0>Lv1 <1>Lv2
...
シンボル：赤
```

| Line | Target rows |
| --- | --- |
| `ネクサス` | `card_types.code = nexus` |
| `3(2)` | `cards.cost = 3`; `card_reductions`: (red, 2), the plain `2` resolved to the card's own colour (single colour here; assumed, pending #9) |
| `/赤/` | `card_colors`: red |
| `皇獣` | `families` `皇獣`; one `card_families` row |
| `<0>Lv1` | `card_levels`: level 1, cores 0, battle_points NULL |
| `<1>Lv2` | `card_levels`: level 2, cores 1, battle_points NULL |
| `シンボル：赤` | `card_symbols`: (red, 1) |

#### Magic (`card_magic.html`)

```text
マジック
4(2)/赤/武迅
【ミラージュ：コスト2(1)(このカードは手札からセットできる)】
...
```

| Line | Target rows |
| --- | --- |
| `マジック` | `card_types.code = magic` |
| `4(2)` | `cards.cost = 4`; `card_reductions`: (red, 2) (assumed: plain `2` = own colour, pending #9) |
| `/赤/` | `card_colors`: red |
| `武迅` | `families` `武迅`; one `card_families` row |
| (no level line) | no `card_levels` rows |
| (no `シンボル：` line) | no `card_symbols` rows |
| `【ミラージュ：コスト2(1)…】` | not a cost: an alternate cost, kept as text in [Effects and keywords](#effects-and-keywords) |

### JP source to code

The normalization stage ([#11](https://github.com/AleFire99/BS_Database/issues/11), [ADR 0008](../adr/0008-normalization-and-translation.md)) maps Japanese source text to lookup codes. The #12 loader only inserts the resulting rows. The mapping is not stored in the database. It is curated as CSV glossaries in `data/glossary/`, loaded and validated by `bs_database.glossary` ([#92](https://github.com/AleFire99/BS_Database/issues/92)). Every `jp` value is exactly what the batspi parser emits.

| File | Columns | Seed |
| --- | --- | --- |
| `colors.csv` | `jp,code,en,notes` | 赤 `red`, 紫 `purple`, 緑 `green`, 白 `white`, 黄 `yellow`, 青 `blue` (all seen in fixtures) |
| `symbols.csv` | `jp,code,en,notes` | the six colour glyphs, 神 `god`, 極 `ultimate`, 全 `any` (reduction wildcard) |
| `card_types.csv` | `jp,code,en,notes` | スピリット `spirit`, ネクサス `nexus`, マジック `magic`, ブレイヴ `brave`, アルティメット `ultimate` |
| `rarities.csv` | `jp,code,en,notes,sort_order` | `C`, `R`, `X`, `XX`, `P`, `EX`, `CP`, 転醒X (`TX`); `CP` and `TX` English names are provisional |
| `variants.csv` | `jp,code,en,notes` | `normal` (empty `jp`, the default), SECRETあり `secret`, フルアート版 `full_art`, パラレルあり `parallel` |
| `product_types.csv` | `jp,code,en,notes` | `booster`, `starter`, `promo`, `magazine`, `collab`, `other`; `jp` is an optional title marker |
| `keywords.csv` | `jp,code,en,notes` | the 14 keywords seen in fixtures; `en` is empty except `mirage` |
| `families.csv` | `jp,code,en,notes,aliases_en,no_split` | the 16 families seen in fixtures; `code` and `en` are empty except 爬獣 |
| `family_legacy_en.csv` | `legacy_en,preferred_en,jp,notes` | the 41 legacy pairs; `jp` is empty except `Rebirth` (爬獣) |

Matching is exact. An unmapped variant note means `normal`, not an error. Other free-text notes (`特別仕様`, `銀蒸着仕様`) are not variants. `EX赤` is not seeded because the parser does not emit it.

### Legacy mapping

This table summarises the gameplay columns only. The complete mapping of every legacy column and JSON key, with the gap list, is in [legacy-mapping.md](legacy-mapping.md).

| Legacy (current-schema.md) | Target | Note |
| --- | --- | --- |
| `core_requirements` | `card_levels` | Renamed. |
| `core_requirements.battlePoints` | `card_levels.battle_points` | snake_case; NULL for Nexus. |
| `core_requirements.cores` (cores needed) | `card_levels.cores` | Unchanged name. |
| `cards.symbol` (free text, e.g. `Red and blue`) | `card_colors` rows | One row per colour, taken from the Japanese text. |
| `colors` | `colors` | Adds White, drops the lowercase/capitalised variants. |
| `families` (machine-translated EN) | `families` + `family_aliases` | JP name becomes the identity; the legacy EN names become aliases. |
| `card_families` | `card_families` | Same shape. |
| reductions (JSON only) | `card_reductions` | Now stored, including 神. |
| `cards.type_id` -> `card_types.name` | `cards.card_type_id` -> `card_types.code` | |

## Effects and keywords

Added by [#31](https://github.com/AleFire99/BS_Database/issues/31), decided in [ADR 0005](../adr/0005-text-first-effects-and-translations.md). Effects are **text-first** (Gate A of epic #8): each effect block of the `<pre>` is stored as printed, with its timing kept as text. Conditions, costs and actions are not parsed in v1. A structured model in the style of BSS_app (`Steps`, `Conditions`, `EffectSteps`) is a future, additive extension that would reference `card_effects` rows; it is not built now.

Effects hang off `cards`, like the gameplay attributes, because a reprint keeps its text. `cards`, `card_levels` and `printings` are shown with key columns only.

```mermaid
erDiagram
    cards ||--o{ card_effects : "has"
    effect_kinds ||--o{ card_effects : "classifies"
    card_effects ||--o{ card_effect_levels : "applies at"
    card_levels ||--o{ card_effect_levels : "activates"
    cards ||--o{ card_levels : "has"
    card_effects ||--o{ card_effect_keywords : "uses"
    keywords ||--o{ card_effect_keywords : "used in"

    cards {
        integer id PK
        text name_jp
    }
    card_levels {
        integer id PK
        integer card_id FK
        integer level
    }
    card_effects {
        integer id PK
        integer card_id FK
        integer position
        integer effect_kind_id FK
        text timing_jp
        text timing_en
        text text_jp
        text text_en
        integer en_source_id FK
        integer en_status_id FK
    }
    effect_kinds {
        integer id PK
        text code UK
        text name
    }
    card_effect_levels {
        integer card_effect_id PK, FK
        integer card_level_id PK, FK
    }
    keywords {
        integer id PK
        text code UK
        text name
    }
    card_effect_keywords {
        integer card_effect_id PK, FK
        integer keyword_id PK, FK
        text parameter_jp
    }
```

### card_effects

One row per effect block in the `<pre>`, in printed order.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `card_id` | INTEGER | NOT NULL, FOREIGN KEY to `cards.id` | |
| `position` | INTEGER | NOT NULL, CHECK `position` >= 1 | Order of the block on the card. |
| `effect_kind_id` | INTEGER | NOT NULL, FOREIGN KEY to `effect_kinds.id` | Kind of block. |
| `timing_jp` | TEXT | | The timing as printed, brackets included (`『自分のアタックステップ』`). NULL when the block has none. Kept as text, not parsed. |
| `timing_en` | TEXT | | English timing, taken from `timings.csv` by exact lookup ([#157](https://github.com/AleFire99/BS_Database/issues/157)); NULL when the timing is absent or not in the glossary. |
| `text_jp` | TEXT | NOT NULL | The effect text as printed: the lines of the block after its header, joined with line breaks. For a `keyword_block` it is the whole `【…】` line. A block ends at the next effect header or at the first of `シンボル：`, `イラスト：` or `フレーバーテキスト：`. |
| `text_en` | TEXT | | English text; NULL until translated, and NULL when the translation is `failed`. |
| `en_source_id` | INTEGER | FOREIGN KEY to `translation_sources.id` | Source of `text_en` only; NULL while untranslated. `timing_en` is curated in the glossary and has no source of its own (ADR 0012 amendment). |
| `en_status_id` | INTEGER | NOT NULL, FOREIGN KEY to `translation_statuses.id` | Defaults to `pending`. |

Table constraint: `UNIQUE (card_id, position)`. How blocks are segmented in older eras, and in Brave and Ultimate cards, is pending #9: only the three fixtures were checked.

### effect_kinds

Lookup (`code` plus English `name`, no Japanese name column).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | Planned: `level` (a `LvN` header with a timing), `constant` (a `LvN` header with no timing), `main` (`メイン：`), `flash` (`フラッシュ：`), `set_active` (`【セット中】`), `keyword_block` (a `【…】` line), `other`. `flash` is seen only in related-card blocks (pending #9); Brave and Ultimate blocks are pending #9. |
| `name` | TEXT | NOT NULL | English display name. |

The kind is derived by the loader from the block header. Whether `level` and `constant` should be one kind is a judgment call; the split follows the two shapes in the fixtures.

### card_effect_levels

Pure junction table. Which levels a block applies to. `Lv1・Lv2` gives two rows. A block with no rows applies to every level or is not level-scoped (Magic). The foreign key to `card_levels` keeps the levels consistent with the card (as BSS_app `EffectLevels`).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_effect_id` | INTEGER | FOREIGN KEY to `card_effects.id` | Part of the composite PRIMARY KEY. |
| `card_level_id` | INTEGER | FOREIGN KEY to `card_levels.id` | Part of the composite PRIMARY KEY. The level must belong to the same card as the effect; checked by the build (a plain foreign key cannot enforce it). |

### keywords

Lookup of keyword abilities written as `【…】`.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | Only `mirage` (`ミラージュ`) is seen in the fixtures. The list is built from the source analysis ([#9](https://github.com/AleFire99/BS_Database/issues/9), [#11](https://github.com/AleFire99/BS_Database/issues/11)) and can grow without a schema change. |
| `name` | TEXT | NOT NULL | English display name, e.g. `Mirage`. |

### card_effect_keywords

Pure junction table with one extra column. Which keywords a block declares.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_effect_id` | INTEGER | FOREIGN KEY to `card_effects.id` | Part of the composite PRIMARY KEY. |
| `keyword_id` | INTEGER | FOREIGN KEY to `keywords.id` | Part of the composite PRIMARY KEY. |
| `parameter_jp` | TEXT | | The parameter as printed, e.g. `コスト2(1)` for Mirage. NULL for a keyword with none. |

The extra column makes this more than a pure junction, but the composite key stays because a keyword appears once per block. Text-first: the alternate cost `コスト2(1)` is **not** split into numbers in v1. The reminder text `(このカードは手札からセットできる)` stays in `card_effects.text_jp`.

### Worked examples (effects)

The blocks come from the `<pre>` of the fixtures in `tests/fixtures/html/`. Ids are illustrative and continue the ids used in [ADR 0004](../adr/0004-card-printing-identity.md): Nexus BS72-069 is card 1, Magic BS72-075 is card 2, Spirit BS72-007 is card 3. Level ids follow [card_levels](#card_levels). Long texts are shortened with `…`; the stored `text_jp` is the full block text. `en_status_id` is `pending` and `en_source_id` NULL in every row, as nothing is translated yet. Effect kinds are shown by code.

#### Spirit BS72-007

`card_levels` (card 3): id 1 = Lv1, id 2 = Lv2.

`card_effects` (card 3):

| id | position | effect_kind | timing_jp | text_jp (start) |
| --- | --- | --- | --- | --- |
| 1 | 1 | `level` | `『自分のアタックステップ開始時』` | 自分の「契約神ルー」すべてのブレイヴ1つにつき、… |
| 2 | 2 | `level` | `『自分のアタックステップ』` | 系統：「武迅」を持つ自分のスピリットがアタックしたとき、… |

`card_effect_levels`:

| card_effect_id | card_level_id | Source header |
| --- | --- | --- |
| 1 | 1 (Lv1) | `Lv1・Lv2` |
| 1 | 2 (Lv2) | `Lv1・Lv2` |
| 2 | 2 (Lv2) | `Lv2` |

`card_effect_keywords`: none. Flavor text goes to `cards.flavor_text_jp` (`ルーの下に集った武芸者たちは、…`).

#### Nexus BS72-069

`card_levels` (card 1): id 3 = Lv1, id 4 = Lv2.

`card_effects` (card 1):

| id | position | effect_kind | timing_jp | text_jp (start) |
| --- | --- | --- | --- | --- |
| 3 | 1 | `level` | `『このネクサスの配置時』` | 自分のネクサスが「ゼウス」だけのとき、…(3 lines) |
| 4 | 2 | `constant` | NULL | 系統：「眷属」/「締皇」を持つ自分の赤のスピリットすべては、… |

`card_effect_levels`:

| card_effect_id | card_level_id | Source header |
| --- | --- | --- |
| 3 | 3 (Lv1) | `Lv1・Lv2` |
| 3 | 4 (Lv2) | `Lv1・Lv2` |
| 4 | 4 (Lv2) | `Lv2`, no timing |

`card_effect_keywords`: none. Flavor text goes to `cards.flavor_text_jp` (`噴火すると、周囲に雷火を落とすオリン随一の山。…`, including the closing `―『創世書記』神世界図125―`).

#### Magic BS72-075

The Magic fixture has no level line, so no `card_effect_levels` rows and no flavor text.

`card_effects` (card 2):

| id | position | effect_kind | timing_jp | text_jp (start) |
| --- | --- | --- | --- | --- |
| 5 | 1 | `keyword_block` | NULL | `【ミラージュ：コスト2(1)(このカードは手札からセットできる)】` |
| 6 | 2 | `set_active` | `『自分のアタックステップ開始時』` | 相手の手元にあるカードの色3色につき、…(2 lines) |
| 7 | 3 | `main` | NULL | 自分はデッキから2枚ドローする。…(4 lines) |

`card_effect_keywords`:

| card_effect_id | keyword | parameter_jp |
| --- | --- | --- |
| 5 | `mirage` | `コスト2(1)` |

The `メイン：` label is not part of `text_jp`: it becomes the kind `main`. Whether `【セット中】` is a block kind or a keyword of its own is pending #9 (the fixture shows it as a header with a timing, so it is a kind here). The `フラッシュ：` label is seen only in related-card blocks, not in a card's own `<pre>` (pending #9).

## Multilingual text

Pattern decided in [ADR 0005](../adr/0005-text-first-effects-and-translations.md), option 1. Every translatable text has a Japanese source column `X_jp` (NOT NULL where the source always has it) and an English column `X_en` (NULL until translated). Each row with English text carries two foreign keys that describe it. A `failed` or `pending` translation leaves `X_en` NULL; the build rule Q024 ([build.md](../architecture/build.md#quality-rules)) fails a build in which an `X_en` still holds placeholder residue from the term protection.

```mermaid
erDiagram
    translation_sources ||--o{ cards : "sourced"
    translation_statuses ||--o{ cards : "states"
    translation_sources ||--o{ card_effects : "sourced"
    translation_statuses ||--o{ card_effects : "states"
    translation_sources ||--o{ families : "sourced"
    translation_statuses ||--o{ families : "states"
    translation_sources ||--o{ family_aliases : "sourced"
    translation_sources ||--o{ products : "sourced"
    translation_statuses ||--o{ products : "states"
    translation_sources ||--o{ brave_details : "sourced"
    translation_statuses ||--o{ brave_details : "states"
    translation_sources ||--o{ ultimate_details : "sourced"
    translation_statuses ||--o{ ultimate_details : "states"

    cards {
        integer id PK
        text name_jp
        text name_en
        text flavor_text_jp
        text flavor_text_en
        integer en_source_id FK
        integer en_status_id FK
        integer flavor_en_source_id FK
        integer flavor_en_status_id FK
    }
    card_effects {
        integer id PK
        text text_jp
        text text_en
        integer en_source_id FK
        integer en_status_id FK
    }
    families {
        integer id PK
        text name_jp
        text name_en
        integer en_source_id FK
        integer en_status_id FK
    }
    family_aliases {
        integer id PK
        integer translation_source_id FK
    }
    products {
        integer id PK
        text name_jp
        text name_en
        integer en_source_id FK
        integer en_status_id FK
    }
    brave_details {
        integer card_id PK, FK
        text fusion_condition_jp
        text fusion_condition_en
        integer en_source_id FK
        integer en_status_id FK
    }
    ultimate_details {
        integer card_id PK, FK
        text summon_condition_jp
        text summon_condition_en
        integer en_source_id FK
        integer en_status_id FK
    }
    translation_sources {
        integer id PK
        text code UK
        text name
    }
    translation_statuses {
        integer id PK
        text code UK
        text name
    }
```

The same two columns are on `products`, `brave_details` and `ultimate_details`; `family_aliases` has `translation_source_id` only. Gameplay and identity diagrams above omit these columns; this diagram is where every translation foreign key is drawn.

### translation_sources

Lookup: where an English text came from.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `batspi` (English name printed on the batspi `<h3>`, added by [ADR 0008](../adr/0008-normalization-and-translation.md)), `official`, `fandom`, `manual`, `machine`. Also used by `family_aliases.translation_source_id`. |
| `name` | TEXT | NOT NULL | English display name. |

### translation_statuses

Lookup: how far a translation has come.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `pending` (not translated yet), `machine` (machine translated, not reviewed), `reviewed` (checked by a person or taken from an official or wiki source), `failed` (the translation did not work). |
| `name` | TEXT | NOT NULL | English display name. |

### Rules

- The Japanese text is the source of truth and is never overwritten by a translation.
- A failed translation is `X_en` NULL with the status `failed`. An error string is **never** stored as text; this fixes the legacy `Error: …` and `Aaaaaa` names.
- `en_source_id` and `en_status_id` describe the row's **non-NULL** English texts, not a single column ([ADR 0008](../adr/0008-normalization-and-translation.md)). A NULL `X_en` always means "not translated". On `cards`, the name and the flavor text have a pair each (`en_*` for `name_en`, `flavor_en_*` for `flavor_text_en`, [ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md)), because the name often comes from batspi (`batspi`/`reviewed`) while the flavor is machine-translated. A card with a name but no flavor has a `pending` flavor pair, so a consumer must not read `en_status_id` as the status of the whole card.
- `en_source_id` is NULL while there is no English text. `en_status_id` is NOT NULL with the default `pending`. Names on lookups are English only, as in [ADR 0003](../adr/0003-naming-and-schema-versioning.md).
- A third language would add `_xx` columns; it is out of scope.
- Full-text search (FTS5) over `cards.name_*` and `card_effects.text_*` is a build option for [#12](https://github.com/AleFire99/BS_Database/issues/12), not designed here.

## Provenance

Which source pages a row was built from, so a build can be reproduced and an error traced back to its page. The raw HTML cache that fills these tables is defined in [#9](https://github.com/AleFire99/BS_Database/issues/9) and [#10](https://github.com/AleFire99/BS_Database/issues/10). `schema_meta.source_snapshot` ([ADR 0003](../adr/0003-naming-and-schema-versioning.md)) identifies the cache snapshot as a whole; these tables identify single pages.

```mermaid
erDiagram
    sources ||--o{ source_pages : "serves"
    cards ||--o{ card_source_pages : "built from"
    source_pages ||--o{ card_source_pages : "feeds"
    products ||--o{ product_source_pages : "built from"
    source_pages ||--o{ product_source_pages : "feeds"

    sources {
        integer id PK
        text code UK
        text name
        text base_url
    }
    source_pages {
        integer id PK
        integer source_id FK
        text url UK
        text fetched_at
        text content_sha256
        text parser_version
    }
    card_source_pages {
        integer card_id PK, FK
        integer source_page_id PK, FK
    }
    product_source_pages {
        integer product_id PK, FK
        integer source_page_id PK, FK
    }
    cards {
        integer id PK
    }
    products {
        integer id PK
    }
```

### sources

Lookup of the sites the data comes from.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `batspi` (batspi.com, Japanese card pages) and `fandom` (battle-spirits.fandom.com, English wiki). |
| `name` | TEXT | NOT NULL | English display name. |
| `base_url` | TEXT | NOT NULL | Site root, used to resolve relative links such as `/card/BS7/small/BS72-007.jpg`. |

### source_pages

One row per fetched page.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `source_id` | INTEGER | NOT NULL, FOREIGN KEY to `sources.id` | |
| `url` | TEXT | NOT NULL, UNIQUE | Page address. |
| `fetched_at` | TEXT | NOT NULL | ISO-8601 UTC timestamp of the fetch. |
| `content_sha256` | TEXT | NOT NULL | Hash of the raw HTML in the cache. |
| `parser_version` | TEXT | NOT NULL | Version of the parser that read the page. |

### card_source_pages

Pure junction table. The pages a card was built from.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | Part of the composite PRIMARY KEY. |
| `source_page_id` | INTEGER | FOREIGN KEY to `source_pages.id` | Part of the composite PRIMARY KEY. |

### product_source_pages

Pure junction table. The pages a product was built from (for example a set list page).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `product_id` | INTEGER | FOREIGN KEY to `products.id` | Part of the composite PRIMARY KEY. |
| `source_page_id` | INTEGER | FOREIGN KEY to `source_pages.id` | Part of the composite PRIMARY KEY. |

The build always has at least one source page per card; whether that is enforced in the schema or by a build check is left to [#12](https://github.com/AleFire99/BS_Database/issues/12).

## Quality

The findings of the build's quality rules ([build.md](../architecture/build.md#rules)), one row per violation, so a consumer such as the review page ([ADR 0013](../adr/0013-static-review-browser.md)) can list them per card. They are written by the build inside its transaction and are derived data: they hold no game information. Loader warnings are not stored, because they have no entity to point at; they are only in the build report.

```mermaid
erDiagram
    quality_rules ||--o{ findings : "raised by"
    cards |o--o{ findings : "about"

    quality_rules {
        text id PK
        text severity
        text title
    }
    findings {
        integer id PK
        text rule_id FK
        text entity_kind
        integer entity_id
        integer card_id FK
        text example
    }
    cards {
        integer id PK
    }
```

### quality_rules

One row per rule that ran, including the rules without findings.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | TEXT | PRIMARY KEY | Rule id such as `Q024`. |
| `severity` | TEXT | NOT NULL, CHECK in `error`, `warning`, `info` | |
| `title` | TEXT | NOT NULL | What the rule checks. |

### findings

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `rule_id` | TEXT | NOT NULL, FOREIGN KEY to `quality_rules.id` | |
| `entity_kind` | TEXT | | `card`, `effect`, `card_number`, `printing`, `card_level`, `product`, `family`, `keyword` or `source_page`; NULL for an aggregate row. |
| `entity_id` | INTEGER | | Primary key of that entity (the `card_numbers` id for `card_number`); NULL when no single entity is meant. Not a foreign key, because the table it points at depends on `entity_kind`. |
| `card_id` | INTEGER | FOREIGN KEY to `cards.id` | The card the finding belongs to, when there is one. |
| `example` | TEXT | NOT NULL | Short human-readable description, the same text as in the report examples. |

## Notices

The legal texts travel inside the database ([policy.md §4](../sources/policy.md#4-redistribution-and-attribution), [#215](https://github.com/AleFire99/BS_Database/issues/215)). The build inserts one row per kind from `bs_database.notices`, the constant module the release notes reuse. Rule Q025 fails the build when the `attribution` or `credit` row is missing.

### notices

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER | PK, 1..n in constant order |
| `kind` | TEXT | UK: `attribution`, `credit`, `takedown` or `data_licence` |
| `text` | TEXT | The notice text; lines separated by `\n` |

## Images

Images belong to the printing, not to the card: BS72-007 has two images for its normal and its secret printing (see [ADR 0004](../adr/0004-card-printing-identity.md)). `printing_images` replaces the legacy `cards.image` path string and the earlier `printings.image` column.

```mermaid
erDiagram
    printings ||--o{ printing_images : "shown by"
    image_sizes ||--o{ printing_images : "sizes"

    printings {
        integer id PK
        integer card_number_id FK
        integer product_id FK
        integer variant_id FK
    }
    image_sizes {
        integer id PK
        text code UK
        text name
    }
    printing_images {
        integer id PK
        integer printing_id FK
        integer image_size_id FK
        integer position
        text source_url
    }
```

### image_sizes

Lookup (`code` plus English `name`).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `code` | TEXT | NOT NULL, UNIQUE | `small` is the `<img>` under `/card/BS7/small/`, `large` is the linked file under `/card/BS7/` (both seen in the fixtures). Whether more sizes exist is pending #9. |
| `name` | TEXT | NOT NULL | English display name. |

### printing_images

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `printing_id` | INTEGER | NOT NULL, FOREIGN KEY to `printings.id` | |
| `image_size_id` | INTEGER | NOT NULL, FOREIGN KEY to `image_sizes.id` | Size of the file. |
| `position` | INTEGER | NOT NULL, DEFAULT 1, CHECK `position` >= 1 | Order of the images of one printing and size (1 = first). batspi shows several images per printing; the build numbers them in page order (#120). |
| `source_url` | TEXT | NOT NULL | Where the image is, as linked by the card page. No file is downloaded or stored ([ADR 0015](../adr/0015-image-links-checked-by-sample-no-local-images.md)); the columns `path`, `sha256`, `width`, `height` and `mime_type` were dropped in #209. |

Table constraint: `UNIQUE (printing_id, image_size_id, position)`. A row says where an image is; the file is never in the artefact.

`position` was added in #120: batspi shows several images of one number (the secret art, a full-art reprint), and the caption links them to a printing only loosely, so the build associates each image with a printing by a cascade ([build.md](../architecture/build.md#rules)) and numbers the images of one printing and size 1, 2, ... in page order. The schema was `0.2.0` from #158 (flavor provenance and `card_class_en`) was `0.3.0` from #184 and is `0.4.0` since #131 (`block_icon` moved from `cards` to `printings`).

### Worked example (BS72-007)

The page links `BS72-007.jpg` and `BS72-007-2.jpg`, each as a small `<img>` and a larger link. Printing ids are those of [ADR 0004](../adr/0004-card-printing-identity.md) (5 = normal, 6 = secret). Which image is the secret art is pending #9 (see ADR 0004), so the mapping below is an assumption: the plain file to the normal printing and the `-2` file to the secret printing.

| id | printing_id | image_size | source_url (relative) |
| --- | --- | --- | --- |
| 1 | 5 (normal) | `small` | `/card/BS7/small/BS72-007.jpg` |
| 2 | 5 (normal) | `large` | `/card/BS7/BS72-007.jpg` |
| 3 | 6 (secret) | `small` | `/card/BS7/small/BS72-007-2.jpg` |
| 4 | 6 (secret) | `large` | `/card/BS7/BS72-007-2.jpg` |

`path`, `sha256`, `width`, `height` and `mime_type` are filled by the image download of #13 and are not in the fixtures.

### Out of scope for v1

Q&A (ADR 0003), the batspi effect-category tags (カード効果 and 発揮タイミング tags outside the `<pre>`, a possible future source) and structured effects.

### card_credits

Credits printed on the card other than the illustrator (`other_credits` of [ADR 0010](../adr/0010-parsed-schema-type-marks-levels-symbols-credits.md)): `プロデュース：`, `ペイント：`, `書：`, `写真：`, `コラボレート：`. Hangs off the card. Not part of the card identity key.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER | PRIMARY KEY | |
| `card_id` | INTEGER | NOT NULL, FOREIGN KEY to `cards.id` | `ON DELETE CASCADE`. |
| `position` | INTEGER | NOT NULL | Order on the page. |
| `role_jp` | TEXT | NOT NULL | Role label as printed, literal Japanese. |
| `name` | TEXT | NOT NULL | Credited name. |
| `note` | TEXT | | Extra text after the name; NULL when absent. |

Table constraint: `UNIQUE (card_id, position)`.

## Parsed fields and their columns

The parsed schema 2.1.0 ([ADR 0010](../adr/0010-parsed-schema-type-marks-levels-symbols-credits.md), [#108](https://github.com/AleFire99/BS_Database/issues/108)) fields are stored as literal Japanese in the columns below ([#119](https://github.com/AleFire99/BS_Database/issues/119)); lookups for them may follow once the values are inventoried.

| Parsed field | Column |
| --- | --- |
| `card_class` | `cards.card_class_jp` |
| `type_mark` | `cards.type_mark_jp` |
| `Level.count_condition`, `note` | `card_levels.count_condition_jp`, `card_levels.note_jp` (`cores` nullable) |
| `SymbolCount.variant`, `color` | `card_symbols.variant_jp`, `card_symbols.color_jp` |
| `other_credits` | `card_credits` |

## BSS_app deviations

Summary of where this model departs from the sister project [BSS_app](https://github.com/AleFire99/BSS_app). The full name mapping, with every BSS_app table, is in [ADR 0003](../adr/0003-naming-and-schema-versioning.md#bss_app--bs_database).

| Deviation | BSS_app | BS_Database | Reason |
| --- | --- | --- | --- |
| Naming style | PascalCase, backtick-quoted, `<Singular>ID` keys | lower snake_case plural, `id` keys, no quoting | Python and SQLAlchemy idiom, continuity with the legacy schema (ADR 0003). |
| Card identity | `Cards.CardID` TEXT primary key (`BSS01-001`) | `cards` + `card_numbers.number` UNIQUE + `printings` | Surrogate keys; reprints, promos and variants without duplicating the card ([ADR 0004](../adr/0004-card-printing-identity.md)). |
| Rarity | free text `Cards.Rarity` | `rarities` lookup, `printings.rarity_id` | Enum-like values are lookups; rarity belongs to the printing. |
| Sets | `Sets` | `products` + `product_types` | Promos, magazines and distributions are releases too. |
| Subtypes | `Subtypes`, `CardSubtypes` | `families`, `card_families`, `family_aliases` | Game term (系統); Japanese name is the identity, machine translations become aliases. |
| Reductions | `CardReductions(ColorID)` | `card_reductions(symbol_id)` | Reductions include the god symbol 神, which is not a colour. |
| Levels | `Core` (`BP`, `Cores`) | `card_levels` (`battle_points`, `cores`) | Plural rule, readable names; `battle_points` NULL for Nexus. |
| Effects | `Effects`, `Conditions`, `Steps`, `EffectSteps` | `card_effects` as text, `card_effect_levels`, `card_effect_keywords`; structured tables deferred | Text-first effects in v1 ([ADR 0005](../adr/0005-text-first-effects-and-translations.md)); a structured model can be added later. |
| Keyword modifier | `EffectKeywords.Modifier` | `card_effect_keywords.parameter_jp` | Kept as printed text, not structured. |
| Languages | no i18n | `_jp`/`_en` columns plus `translation_sources` and `translation_statuses` | Japanese source is kept; translation provenance is tracked (ADR 0005). |
| Provenance and images | none | `sources`, `source_pages`, link tables, `printing_images`, `image_sizes` | Reproducible builds and per-printing images. |
| Versioning | none | `PRAGMA user_version` and `schema_meta` | Cheap compatibility check (ADR 0003). |
| Q&A | `QA_cards`, `QA_keywords` | none | Out of scope for v1. |

## DDL

The DDL and the static lookup seeds live in [`src/bs_database/schema.sql`](../../src/bs_database/schema.sql), the single source of truth ([ADR 0011](../adr/0011-schema-sql-source-of-truth-without-migrations.md), [#119](https://github.com/AleFire99/BS_Database/issues/119)); this document no longer repeats it. `tests/test_schema_sql.py` checks that the table set equals the entities of the complete ER diagram. Notes on the choices:

- `PRAGMA user_version = 400` is schema `0.4.0` (#131 moved `block_icon` from `cards` to `printings`; #184 added `quality_rules` and `findings`; #158 made it `0.2.0`; a breaking change in 0.x is a minor bump) under the `major * 10000 + minor * 100 + patch` encoding of ADR 0003.
- Constraints are named `pk_`, `fk_`, `uq_`, `ck_` and `ix_` followed by `<table>_<cols>`. Primary keys are table constraints on an `INTEGER` column, which SQLite still treats as the rowid alias.
- `en_status_id` and `variant_id` default to `1`; `schema.sql` seeds `pending` and `normal` with id 1. The other lookups (colors, card types, rarities, product types, families, keywords, symbols, further variants) are filled by the loader from `data/glossary`.
- A foreign key in SQLite cannot check that a `card_levels` row belongs to the same card as the `card_effects` row, nor that a `brave_details` card has type `brave`; the build checks both.
- Indexes are added on foreign key columns that no primary key or unique constraint already leads with. The translation foreign keys point at tiny lookups and are not indexed.

## Deck regulation

Schema 1.1.0 ([#231](https://github.com/AleFire99/BS_Database/issues/231), [ADR 0017](../adr/0017-deck-regulation-and-format-legality.md)); the rules are in [deck-construction.md](../rules/deck-construction.md). Additive only: `cards.deck_limit` and `cards.type_mark_jp` stay.

```mermaid
erDiagram
    formats ||--|| deck_rules : "has"
    formats ||--o{ card_regulations : "limits"
    formats {
        integer id PK
        text code UK
        text name_en
        text name_jp
    }
    deck_rules {
        integer format_id PK, FK
        integer min_cards
        integer max_cards
        integer default_copies
    }
    card_regulations {
        integer id PK
        text deck_name_key UK
        integer format_id FK, UK
        text status
        integer max_copies
        text source UK
        text as_of
    }
```

### formats and deck_rules

Seeded by `schema.sql`: `standard` (スタンダード) and `eternal` (エターナル). `deck_rules` has one row per format: `min_cards` 40, `max_cards` NULL (no upper limit), `default_copies` 3.

### card_regulations

One row per name key, format and source. `status` is `banned`, `limited` or `unlimited`; `max_copies` is 0, n or NULL accordingly. `source` is `type_mark` (the batspi type line, the official list) or `card_text` (a limit printed in the card text). `as_of` is the ISO date of the crawl. The table is empty until [#233](https://github.com/AleFire99/BS_Database/issues/233) fills it. `deck_name_key` joins `cards.deck_name_key`, not a foreign key, because a key can be a combined flip name.

### card_format_legality (view)

One row per card and format: `card_id`, `format_code`, `legal` (0/1) and `max_copies` (NULL = no limit). The `type_mark` regulation beats `card_text`. Banned gives `legal` 0 and `max_copies` 0; with no regulation `max_copies` is `deck_rules.default_copies`. Standard also needs a printing of one of the card's numbers with a letter block icon (`GLOB '[A-Z]*'`).
