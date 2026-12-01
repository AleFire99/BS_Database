# Translation quality, v0.6.0

Results of the first full-corpus run of the machine translation (engine `quickmt-ja-en+prot3`, [ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md)) and of the 200-row review of the effect texts ([#161](https://github.com/AleFire99/BS_Database/issues/161), epic [#147](https://github.com/AleFire99/BS_Database/issues/147)). The engine, cache and statuses are described in [translation.md](../architecture/translation.md).

> Status: skeleton. The run numbers and the review results are filled in as the run and the grading finish.

## Bars

| Measure | Population | Bar |
| --- | --- | --- |
| Ok share | graded `machine` effect rows of the sample | at least 85% |
| Failed share | distinct effect texts of the whole run (`failed`) | below 2% |

A row is `ok` when it is understandable and rules-correct. The failed share is measured separately over all effects, so the ok share is "of the translated rows" and both numbers are reported.

## Procedure

The run writes into a new directory and the tree is swapped in afterwards, so that the tests never read a half-written `data/normalized`. Everything under `data/` is git-ignored.

```bash
BSDB_NORMALIZED_DIR=data/normalized_new uv run bsdb normalize     # not --strict: the output always exists
uv run bsdb build --out data/battle_spirits.db --built-at <ISO timestamp>   # build from the new tree
uv run python tests/tools/sample_translations.py sample data/battle_spirits.db --seed 161 --n 200 \
    --out data/review/translation_sample.csv
uv run python tests/tools/sample_translations.py score data/review/translation_sample.csv \
    --report data/normalized_new/_report.json
```

Resuming after an interruption is a re-run of the same command: results are cached per string, and `failed` and `pending` are never cached.

## Run

| Item | Value |
| --- | --- |
| Engine | TBD |
| Pages written / failed | TBD |
| Wall time, hardware | TBD |
| Re-run (pure cache hit, `sent=0`) | TBD |

Coverage per field (distinct Japanese texts):

| Field | Distinct | Machine | Failed | Pending |
| --- | ---: | ---: | ---: | ---: |
| Effects | TBD | TBD | TBD | TBD |
| Flavor texts | TBD | TBD | TBD | TBD |
| Conditions | TBD | TBD | TBD | TBD |
| All texts | TBD | TBD | TBD | TBD |

Build report: Q024 (must be 0), Q041, Q042 and Q050 counts: TBD.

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

TBD (the output of `score`, the defect table and the verdict against the bars).

### Defects and glossary fixes

TBD.
