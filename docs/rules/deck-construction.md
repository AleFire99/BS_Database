# Deck construction rules

Status: spike result, as of **2026-12-08** (task [#230](https://github.com/AleFire99/BS_Database/issues/230), epic [#229](https://github.com/AleFire99/BS_Database/issues/229)).

This page **summarizes** the official deck-construction rules in our own words and cites where each comes from. It reproduces no official text, because the official sites ask visitors not to reuse their content ([policy.md §1](../sources/policy.md#1-sources-in-scope), [official.md §2](../sources/official.md#2-reuse-note), [ADR 0006](../adr/0006-scraping-and-redistribution-policy.md)). The official pages were only read by hand for research; the pipeline never fetches them. The database mirrors the **batspi.com marks** (type-line `禁止カード` / `制限カード<n>`), not the official page itself, so it can lag the official list (see [batspi vs official list](#batspi-vs-official-list)).

## Sources

All accessed 2026-12-08. "Rule no." below means the numbered rule in the Standard Official Rules.

| Id | Source | URL | Version / revision |
| --- | --- | --- | --- |
| S1 | Standard Official Rules (comprehensive rules, English, Asia) | <https://asia-en.battlespirits.com/pdf/comprehensive-rules-standard.pdf> | Ver.1.0, last updated 2026-04-01 |
| S2 | Official Rule Manual [STANDARD] | <https://asia-en.battlespirits.com/pdf/official-rule-manual_standard.pdf> | Ver.1.0 (no date printed) |
| S3 | Official Rule Manual [ETERNAL] | <https://asia-en.battlespirits.com/pdf/official-rule-manual_eternal.pdf> | Ver.17.0 (no date printed) |
| S4 | Banned and restricted cards, Japanese site | <https://www.battlespirits.com/rule/limited.php> | applies from 2026-11-21, announced 2026-10-30 |
| S5 | Banned and restricted cards, Asia English site (same list) | <https://asia-en.battlespirits.com/rule/limited.php> | applies from 2026-11-21, announced 2026-10-30 |
| S6 | BANDAI CARD GAMES Floor Rules (Asia) | <https://www.carddass.com/bcg/en/pdf/floor-rule-forasia.pdf> | Ver.2.3.0, last updated 2026-11-13 |
| S7 | Floor rules, Japanese, Battle Spirits | <https://www.battlespirits.com/pdf/floor-rule.pdf?ver1.4> | Ver.1.4, last updated 2022-05-01 (superseded by S6; context only) |
| S8 | batspi.com list page (secondary, community wiki) | <https://batspi.com/index.php?禁止・制限カードリスト> | "45th revision", applies from 2026-11-21 |

The rule index page <https://asia-en.battlespirits.com/rule/> links S1 to S3, S5 and S6 and shows no revision dates. No Japanese-language comprehensive-rules PDF was found (search and the JP rule page, which is rendered by script, gave nothing): **unknown** whether one exists.

## Formats

- There are two formats: **Standard** and **Eternal** (S1 rule 1-1-1; S2, S3 "About the official rules").
- **Standard** allows only cards whose block icon contains a **letter**. **Eternal** allows every released card except banned ones (S1 2-13-1-2-1; S3 "Restrictions on usable cards").
- A card with a numbered block icon, or none, is Eternal-only (S1 2-13-1-2-1).
- When a card is reprinted with an update, the card takes the **newest** block icon, letter or number (S1 2-13-1-4). Legality is therefore decided from the latest printing, not from any printing.
- Rotation: for 2026-04-01 to 2027-03-31 only the letter **`A`** is usable in Standard, and the pool changes periodically afterwards (S2 "Restrictions on usable cards"). The rule for later periods and the letter that follows `A` are **unknown**.
- The two formats differ in more than the card pool: S3 says some rules differ. S1 is titled for Standard only, and no Eternal comprehensive rules were found (Eternal is documented in S3).

## Deck size and contents

| Rule | Summary | Source |
| --- | --- | --- |
| Size | 40 cards or more; no upper limit | S1 6-1-1; S2, S3 "Deck" |
| Card kinds | Only Spirit, Nexus and Magic cards (Ultimate, Brave and other kinds in the Eternal manual are deck cards too; see [Special card kinds](#special-card-kinds)) | S1 6-1-1-1, 3-2-2, 3-3-2, 3-4-2 |
| Cores | Cores and the Soul Core are prepared separately and are **not** part of the deck | S1 6-2-1-1, 5-7; S2 "Core" |
| Checked | The deck must satisfy these rules when it is presented before the game | S1 6-2-1-1 |
| Floor rules | An illegal deck (size, copies, banned or restricted card) is a violation of the tournament rules | S6 (violations list); S7 |
| New cards | At official tournaments a card with a new card number may be used only 7 days after its first sale; the Battle Spirits supplement waives this for sanctioned tournaments | S6 "Cards that can be used" |

**Assumption:** S1 6-1-1-1 names Spirit, Nexus and Magic; Ultimate and Brave cards (Eternal manual) are Spirit-like deck cards. The exact card-type list for Eternal is not in a numbered rule we could read.

## Copy limit and card names

- At most **3 copies per card name** (S1 6-1-1-2). Different illustration or card number does not matter: the same name is the same card for the limit (S2, S3 "Deck").
- A name that ends with a same-name identification number such as `[2]` is a **different name** from the bare name and from other numbers; each may have 3 copies (S1 2-1-4, 6-1-1-2-1). The number is ignored during play but counts in deck construction.
- A name a card **gains through its text** counts as its real name, also for deck construction (S1 2-1-3).
- Cards with the same card number are the same card, and a reprint uses the text of the newest version (S1 2-12-3, 2-12-4).
- Eternal only (S3 "Deck"): flip cards (Rebirth, Japanese 転醒) count under the name made of **both faces' names**, so cards with a different A or B name are different cards.
- Eternal only (S3 "Deck"): a deck may hold only one kind of Contract card (up to 3 copies).
- Banned and restricted designations are **by card name** per batspi ("same-name cards with a different number are restricted together", S8). The official page lists numbers, usually in pairs (original and revival), which is consistent with that but is not stated there (S4).

**What this means for the DB.** ADR 0004 splits errata and remakes into separate `cards` rows, so the limit must be counted per **name**, not per `cards.id`. In the v1.0.0 DB 952 `name_jp` values are shared by more than one `cards` row (14,693 rows, 13,683 distinct names; `sqlite3`, 2026-12-08). Example pairs: `くノ一ジョロウ` as BS12-019 and BS43-RV012; `MOGERAII-SRF` as BSC26-040 and CB28-RV013.

**`[n]` markers are in the data, as a full-width suffix.** Checked on the raw cached HTML and the parsed tree (#232): batspi shows the marker as a space and `［n］` after the name (`オメガモン ［2］`, `メタルグレイモン ［2］` in set SD45; link targets carry it too) and the parser keeps it in `name_jp`. In the v1.0.0 DB 292 `cards.name_jp` values end in `［<digits>］` after a space (223 distinct bare names; the earlier check looked for ASCII `[n]` only). 248 other names contain `［…］` for another reason (for example `エビラ［2004］`, a year, with no space). So `cards.name_jp` is already the per-name key for the copy limit; a rule on the full-width marker with a space can tell the two apply (#233, #234).

## Card-text overrides

- Some cards change their own deck limit in their text: 「デッキに何枚でも」 (any number) and 「N枚まで入れることができる」 (up to N). Measured on the parsed data in #232: 27 cards say the first, 6 say 「N枚まで入れることができる」 (20, 5 or 29 copies), 4 say 「N枚しか入れられない」 (1 copy) and 1 (菌床) says it cannot be put in a deck at all (treated as banned by its own text). All have `deck_limit` NULL.
- The Standard rules do not name text overrides in 6-1. They say only that tournament designations can override the limit (S1 6-1-1-2-2). **Assumption:** card text prevails over the default 3, and the list prevails over text, because S4 adds that a banned pair's limit prevails over card text (the pair list is empty now).
- A text override is a limit **per name** too.

## Banned and restricted list

Designations apply in **official and sanctioned tournaments** (S1 6-1-1-2-2; S4). S4 and S5 do not name a format and there is **one list**, with no Standard-only list. The Asia rule index puts the page under both formats' rules (S5) and both manuals link to it (S2, S3 "Banned & Restricted Cards (Standard)" and "(Eternal)", which point to the same page). So the list applies to **both** formats. **Assumption:** the two manual links reach the same page, because only one list page exists on each site.

List as of S4 (applies from 2026-11-21; announced 2026-10-30), counted by us on 2026-12-08:

| Category | Meaning | Entries | Notes |
| --- | --- | ---: | --- |
| 禁止 (banned) | 0 copies | 86 | 85 distinct card numbers. 10 were added on 2026-11-21 (6 names: 4 original-plus-revival pairs and 2 singles). Flip card BS56-072 is listed per face |
| 制限<1> | 1 copy | 88 | 81 distinct numbers; flip cards are listed per face (A and B) |
| 制限<2> | 2 copies | 0 | never used since the system began (S8) |
| 制限<20> | 20 copies, raises the limit | 1 | P16-26 BooBooマン |
| 禁止ペア (banned pair) | two named cards may not both be in a deck | 0 | the limit of a pair prevails over card text |

- **Group bans** (cards excluded as a class): non-Japanese-version trading cards, cards with a GX number (anime character cards), and non-paper cards such as changing cards (S4, S8).
- **Cadence:** irregular, a few times a year (S8; the epic estimated 2 to 4, not confirmed by an official source). Past revisions exist (S8 links 45 of them); historical versions are out of scope for the DB.
- Cards on the list may be released from it later, depending on the environment at the time of the update (S4).
- Tournaments can add their own restrictions, for example diva- or collab-only events (S8).

## Special card kinds

| Kind | Deck-construction fact | Source |
| --- | --- | --- |
| Flip card (転醒, Rebirth, two faces) | Name for the limit is both names combined (Eternal). Faces not in the deck proper are kept outside it via a checklist card; faces need opaque sleeves. Banned and restricted entries list **each face** with its own number | S3; S6; S4 |
| Contract card (契約, Contract Grandwalker Nexus) | Only one contract card kind per deck, up to 3 copies (Eternal) | S3 "Deck" |
| Ultimate (アルティメット), Brave | Normal deck cards; no extra deck rule found | S3 |
| Advent (煌臨) | An effect on Spirit cards, no deck rule found | S3 |
| Magic, Nexus | Same limits as Spirits | S1 |

No deck-construction rule for 煌臨 or アルティメット was found: **unknown** beyond the above. The Standard manual (S2) mentions no flip or contract cards; whether any such cards will have a letter block icon is **unknown**. In the v1.0.0 DB none of the 274 flip front faces has a printing with block icon `A`.

[ADR 0014](../adr/0014-flip-card-faces-linked-per-number.md) stores each face as its own card number (`card_faces`, 274 pairs). Note the tension with S3: a physical card counts once, under the combined A and B name, while ADR 0014 gives each face its own `name_jp`. Counting must use the pair, not each face.

## Mapping to the database

| Rule | DB column or table today | Gap | Sub-issue |
| --- | --- | --- | --- |
| Formats, Standard and Eternal | none | No format table | [#231](https://github.com/AleFire99/BS_Database/issues/231) |
| Standard = letter block icon of the newest printing | `printings.block_icon` (`A` on 107 printings, 91 cards; 1 to 13 elsewhere; NULL on 7,596) | Newest printing is not defined; NULL means no icon or unknown; rotation letters unknown | #231, [#233](https://github.com/AleFire99/BS_Database/issues/233) |
| Deck size 40, default 3 copies | none | Rule data per format | #231 |
| Banned (0 copies) | `cards.type_mark_jp = '禁止カード'` (73 cards) | A type mark, not a ban; no source or as-of date | [#232](https://github.com/AleFire99/BS_Database/issues/232), #233 |
| Restricted <n> | `cards.deck_limit` (84 at 1, 1 at 20) | One value per card, no as-of date or per-name key | #231, #232, #233 |
| Text override (何枚でも, N枚まで) | effect text only; `deck_limit` NULL on 34 cards | Not parsed | #232 |
| Per-name counting | `cards.name_jp`; 952 names are shared by more than one card | No name key; `[n]` marker is in `name_jp` as `［n］` after a space (see above) | #231, #233, [#234](https://github.com/AleFire99/BS_Database/issues/234) |
| Flip faces | `card_faces` (274 rows) | Limit key must be the combined name; ban list lists faces separately | #231, #234 |
| Contract: one kind per deck | `card_types` only | No rule data; Eternal-only | #234 (Eternal check in the validator) |
| Banned pairs, 制限<2> | none | Empty today; store only | #231 |
| Group bans (non-JP, GX, non-paper) | none | Out of the DB's card set by construction (**Assumption:** the DB holds Japanese paper cards only; `GX` numbers are not checked) | #233 |
| As-of date of the list | `card_regulations.as_of` and the build report `regulations` | Done in #233 (not in `notices`: fixed texts only) | #233, [#235](https://github.com/AleFire99/BS_Database/issues/235) |

## batspi vs official list

Method: four plain requests to batspi.com, 11 s apart (robots.txt, FrontPage, ルール, 禁止・制限カードリスト; no `cmd=`, `plugin=` or `word=` URLs), then comparison with the official page (S4) by card number against the v1.0.0 release DB, 2026-12-08.

- batspi has a list page titled for banned and restricted cards, in the "ルール" menu. It says the list is announced on the official site and is by card name. It shows the **45th revision, applies 2026-11-21** (S8). Its counts: banned 87 (we read page 1 of 2, 46 numbers, all on the official list), 制限<1> 88, 制限<20> 1, 制限<2> and pairs empty. It has **no format split**: one list, as on the official site.
- Banned: S4 says 86 entries; batspi says 87. **Assumption:** the one extra is `EX017`, listed separately on batspi (the DB gives `P043` and `EX017` to one card), while the official page writes `P043 / EX017` as one entry. Page 2 was not read (request budget).
- Restricted <1>: counts agree, 88 on both pages. <20>: BooBooマン on both, and the DB has `deck_limit = 20` for it.
- **DB vs official page** (the DB was built from batspi data crawled 2026-11-15 to 2026-11-21, before the revision):
  - 禁止: 72 of the 85 official numbers carry `禁止カード` in the DB (after normalizing `(A)/(B)` and `RV X02` forms). **10 numbers are unmarked**: the 2026-11-21 additions BS02-106, BS46-RV012, BS04-102, BS46-RV011, BS11-075, BS46-RV010, BS17-073, BS46-RV009, BS31-105 and BS56-076. The batspi list page already shows them as banned, so this is crawl lag, not a batspi lag. The DB has **no** banned mark that the official page lacks.
  - 制限<1>: 79 of the 81 official numbers match `deck_limit = 1` (including per-face numbers such as `BS52-TX01(A)`).
  - **5 official numbers are not in the DB at all**: BS03-030, SD02-014, SD68-007 (banned), SD55-TX01, SD57-006 (restricted). This is a coverage gap of the crawl, **unknown** whether batspi lacks them.
  - Number formats differ: the DB writes flip faces as `X(A)`/`X(B)` and keeps a space in some numbers (`BS43-RV X06`), so the join must normalize.
- **Lag risk:** the DB only knows marks as batspi showed them at crawl time, and a revision (roughly 2 to 4 a year) is invisible until the next crawl. The release states the date it mirrors as `as_of` = the crawl date of the card pages (#233). The pipeline does not fetch the list page, so no automatic lag check exists; a fresh crawl picks up a revision. The 10 unmarked 2026-11-21 additions appear after the next crawl.

## Open questions

| Question | Status |
| --- | --- |
| Does the JP list apply to Standard, Eternal or both? | Resolved: one list on both sites, no format named, no Standard-only list; applies to both (S4, S5, S8) |
| Is there a separate Standard banned list? | Resolved: no |
| Do batspi marks match the official list? | Resolved with caveats: no false marks; 10 additions missing (crawl timing); 5 numbers not in the DB |
| How many entries per category? | Resolved: 86 / 88 / 0 / 1 / 0 (banned, <1>, <2>, <20>, pair) |
| Is the 制限<2> category used? | Resolved: empty, and never used (S8) |
| Is there a Japanese comprehensive rules PDF? | Unknown: not found |
| Which letter follows `A`, and when does Standard rotate? | Unknown: only the 2026-04-01 to 2027-03-31 period is documented |
| Do `[n]` markers survive in batspi names? | Yes, as `［n］` after a space in `cards.name_jp` (292 names, #232) |
| Is a text-override limit overridden by the list? | Assumption: list over text; only stated for banned pairs |
| Contract card rule in Standard; flip cards in Standard | Unknown (Eternal manual only) |
| Does the list apply to events with their own regulations? | Unknown: S8 says such events can differ |

## Decisions taken in this spike

Taken by the orchestrator under the epic's Gate A, recorded in the PR for #230:

- **Standard legality** uses the block icon of the **newest** printing (S1 2-13-1-4), not any printing. #231 defines the view accordingly.
- **Flip cards** count under the pair's combined name, and **Contract** cards are limited to one kind per deck in Eternal. Both are checks in `bsdb deck validate` (#234); the name key in #231 uses the `card_faces` pair.
- **No lag guard** that reads the batspi list page: that would be a separate ban-list fetch, which the epic rules out. `as_of` is the crawl date.
- The 5 official numbers missing from the DB and the unknown `[n]` marker are known gaps, documented here. The `[n]` marker is not a gap: it is kept in `name_jp` as `［n］` after a space (#232).
