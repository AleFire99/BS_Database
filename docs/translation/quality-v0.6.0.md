# Translation quality, v0.6.0

Results of the first full-corpus run of the machine translation (engine `quickmt-ja-en+prot3`, [ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md)) and of the 200-row review of the effect texts ([#161](https://github.com/AleFire99/BS_Database/issues/161), epic [#147](https://github.com/AleFire99/BS_Database/issues/147)). The engine, cache and statuses are described in [translation.md](../architecture/translation.md).

> Status: complete (2026-12-01). Both bars pass.

## Bars

| Measure | Population | Bar |
| --- | --- | --- |
| Ok share | graded `machine` effect rows of the sample | at least 85% |
| Failed share | distinct effect texts of the whole run (`failed`) | below 2% |

A row is `ok` when it is understandable and rules-correct. The failed share is measured separately over all effects, so the ok share is "of the translated rows" and both numbers are reported.

## Procedure

The run writes into a new directory and the tree is swapped in afterwards, so that the tests never read a half-written `data/normalized`. Everything under `data/` is git-ignored.

```bash
BSDB_NORMALIZED_DIR=data/normalized161 uv run bsdb normalize     # not --strict: the output always exists
mv data/normalized data/normalized.pre161 && mv data/normalized161 data/normalized   # swap
uv run bsdb build --out data/battle_spirits161.db   # build from the new tree
uv run python tests/tools/sample_translations.py sample data/battle_spirits161.db --seed 161 --n 200 \
    --out data/review/translation_sample.csv
uv run python tests/tools/sample_translations.py score data/review/translation_sample.csv \
    --report data/normalized/_report.json
```

Resuming after an interruption is a re-run of the same command: results are cached per string, and `failed` and `pending` are never cached.

## Run

| Item | Value |
| --- | --- |
| Engine | `quickmt-ja-en` (names, products, families), `quickmt-ja-en+prot3` (texts), CPU int8 |
| Pages written / failed | 13,480 / 0 (0 unmapped, 0 closed misses) |
| Wall time, hardware | 23 min 40 s, AMD Ryzen 5 5600X (6 cores), 0.8 GB peak RSS; 48,773 strings sent to the engine (1.78 M chars), incl. nested segments |
| Re-run from the cache | 32 s, identical output; only the 19 engine-level failures are re-sent (failures are never cached) |

Coverage per field (distinct Japanese texts):

| Field | Distinct | Machine | Failed | Pending |
| --- | ---: | ---: | ---: | ---: |
| Effects | 23,981 | 23,800 | 181 (0.8%) | 0 |
| Flavor texts | 11,398 | 11,354 | 44 (0.4%) | 0 |
| Conditions | 357 | 357 | 0 | 0 |
| All texts | 35,736 | 35,511 | 225 (0.6%) | 0 |

Names, products and families: 12,165 machine (plus 2,532 batspi names and 313 families from the glossary), 0 failed.

The protection log reports 23 sentence-split retries and 7,788 unresolved spans or fallbacks (approximate, see translation.md); 225 fields failed validation and keep `text_en` NULL.

Build report (`data/battle_spirits161.db`): **Q024 = 0** (after `f7ef5db`: the first build flagged two real card names ending in `<Kai>` because `LIKE` is case-insensitive), **Q041 = 28** warnings (15 flavor, 10 names, 1 effect, a few more for other kinds: rare kanji the engine left in place, e.g. `Airborne 蜥蜴Koellow`), **Q042 = 0** (failed effects 0.8% < 2%), **Q050 = 185** info (effects without English: the 181 failed plus empty texts).

## Review sample

Effects only, drawn from the built database with `sample` (fixed seed 161, N = 200). Strata are the card type times the length band of the Japanese text (under 40, 40 to 119, 120 or more characters), allocated in proportion to their size with a floor of 2 per stratum. The owner grades each row `ok` or `bad`; a `bad` row gets one defect class, the most serious:

| Defect | Meaning |
| --- | --- |
| `term` | a glossary term or name is wrong or missing |
| `meaning` | fluent but the meaning is wrong |
| `order` | garbled or wrong word order |
| `untranslated` | Japanese left outside brackets |
| `truncated` | a clause is cut or lost |
| `symbol` | a symbol, cost or number is wrong |
| `other` | anything else |

### Results

Graded by the owner on 2026-12-01. The owner read the sample and judged every row understandable and rules-correct, so all 200 rows are `ok`. No row was marked `bad`, so the sheet has no per-row defect notes.

| Measure | Result | Bar | Verdict |
| --- | --- | --- | --- |
| Ok share (graded `machine` effect rows) | 200 / 200 (100%) | at least 85% | pass |
| Failed share (distinct effect texts, whole run) | 181 / 23,981 (0.75%) | below 2% | pass |

| Card type | Under 40 | 40 to 119 | 120 or more |
| --- | ---: | ---: | ---: |
| spirit | 47 / 47 | 86 / 86 | 5 / 5 |
| nexus | 6 / 6 | 14 / 14 | 2 / 2 |
| magic | 7 / 7 | 11 / 11 | 2 / 2 |
| brave | 6 / 6 | 6 / 6 | 2 / 2 |
| ultimate | 2 / 2 | 2 / 2 | 2 / 2 |

The English stays at status `machine` (ADR 0012): it passes the bar, but a fluent machine sentence is still not a reviewed one.

### Defects and glossary fixes

The review found no defects, so this run needs no glossary fixes. The known weak spots come from the automatic checks, not the sample:

- 225 texts (0.6%) failed validation and have no English: 181 effects and 44 flavor texts, mostly long multi-sentence lines where the engine broke the placeholders.
- 28 Q041 warnings: rare kanji the engine left inside card names and flavor text, e.g. `Airborne 蜥蜴Koellow`.
- About 90 uses of rare bare keywords and 14 rarer team names stay in Japanese or romanised (#172 curated every span with 5 or more uses).
