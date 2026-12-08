# 0014. Flip card faces linked per number

- Status: Proposed
- Date: 2026-12-06

## Context

A flip card prints two faces with the numbers `X(A)` and `X(B)`, titled `A／B`. Under the [ADR 0004 amendment](0004-card-printing-identity.md#amendment-2026-11-21-63), each face is its own card, because the faces have different gameplay. Consumers still need to show both sides of one physical card. [#125](https://github.com/AleFire99/BS_Database/issues/125) asks for a link.

On the full data there are 274 `(A)` numbers and 274 `(B)` numbers, and every `X(A)` has an `X(B)` (the same number with the suffix swapped). But a card is not always one face of one pair. The card 竜騎士ソーディアス・ドラグーン has two numbers, `BS53-TX01(A)` and `BS56-TX03(A)` (a reprint with equal gameplay, so one card). Their back faces are two different cards: `BS53-TX01(B)` 龍騎皇ドラゴニック・アーサー and `BS56-TX03(B)` 竜騎士皇帝グラン・ドラゴニック・アーサー.

## Decision drivers

- The link must be correct for the reprint case above.
- Additive change that needs no migration ([ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md)).
- Filled from data already in the loader (the numbers), with no new source.
- Simple for consumers: one join.

## Options considered

1. **`cards.face_of` column**: a nullable foreign key from a card to its other face. It is cheap, but a card has one value, so the reprint card cannot point to two different back cards.
2. **Card-level pair table**: one row per pair of cards. It has the same problem: a card can belong to two pairs, and a consumer cannot tell which number goes with which back face.
3. **Number-level `card_faces` table**: one row per `X(A)`/`X(B)` pair, with foreign keys to `card_numbers`. It follows the printed numbers, so every pair is exact.

## Decision

Option 3. The table `card_faces (id, front_number_id UNIQUE, back_number_id UNIQUE)` links the number ids; `(A)` is the front and a check forbids a row to link a number to itself. The build pairs each `(A)` number with the same number ending in `(B)`, in front-number order. A face without its partner adds the loader warning `flip_face_unpaired` and gets no row. No SQL quality rule is added, because the loader already reports the only failure. The schema stays at 0.4.0 (unreleased, the table is additive). The review browser shows "Other face" on each number that has a row.

## Consequences

### Positive

- The reprint case is exact: two rows, two different back cards.
- Cards that are not flip cards are unaffected.
- A card reaches its faces through its numbers, with one join.

### Negative and costs

- A consumer that wants the other face of a card must go through its numbers, and a card can have several.
- The pairing relies on the printed `(A)`/`(B)` suffix. A new naming scheme needs a loader change.

### Follow-up

- [#126](https://github.com/AleFire99/BS_Database/issues/126): links between remakes stay out of scope.

## Links

- Issue: [#125](https://github.com/AleFire99/BS_Database/issues/125)
- [ADR 0004](0004-card-printing-identity.md), [ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md)
