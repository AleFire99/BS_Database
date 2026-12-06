# Translation

The translator ([#94](https://github.com/AleFire99/BS_Database/issues/94), [ADR 0008](../adr/0008-normalization-and-translation.md)) turns Japanese texts into English with a pluggable engine and a persistent cache. It lives in `src/bs_database/translate/`. It is wired into `bsdb normalize` by [#95](https://github.com/AleFire99/BS_Database/issues/95) (see Wiring). Effect, flavor and condition texts go through term protection ([ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md), epic [#147](https://github.com/AleFire99/BS_Database/issues/147)); names do not.

## Components

| Module | Role |
| --- | --- |
| `types` | `Translator` protocol, `TranslationResult(text, status, engine)` (`engine` is the name of the engine that produced the result, for example `quickmt-ja-en+prot3`), language codes `jp` and `en` |
| `null` | `NullTranslator`: every text is `pending`, no I/O |
| `quickmt` | `QuickMTTranslator`: the offline quickmt ja-en engine (CTranslate2 + SentencePiece, lazy imports) |
| `cache` | `TranslationCache`: SQLite, keyed by (engine, src, tgt, sha256 of the text) |
| `cached` | `CachedTranslator`: cache first, optional character budget, one INFO log line per call |
| `protect` | Term protection (#156): span masking, token validation, `GlossaryResolver`, restore; `plan_span` (a parameter span into a `SpanPlan` template with slots and nested JP segments) and `render_plan` (#167) |
| `protected` | `ProtectedTranslator`: per-line batch, validation, sentence-split retry |
| `factory` | `make_translator(settings, max_chars=None, protect=None)` picks the engine; `protected(base, config)` wraps an existing translator |

## Flow

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as CachedTranslator
    participant K as TranslationCache
    participant D as QuickMTTranslator
    C->>T: translate(texts)
    T->>K: get_many(texts)
    K-->>T: hits
    opt over budget -> pending
        T-->>T: skip the text
    end
    loop each chunk of 50
        T->>D: translate(chunk)
        D-->>T: results
        T->>K: put_many(machine results)
    end
    T-->>C: one result per text, in order
```

## Results and statuses

Every call returns one result per input text, in the same order. The status uses the [ADR 0005](../adr/0005-text-first-effects-and-translations.md) codes:

| Status | Meaning | Cached |
| --- | --- | --- |
| `machine` | translated by the engine, or found in the cache | yes |
| `pending` | not attempted: blank text, over the character budget, or the null engine | no |
| `failed` | attempted but errored, or rejected by the protection layer (validation failed after the retry, or the identical-text rule); `text` is `None`, never an error string | no |

Neither `pending` nor `failed` is cached, so the next run retries them. A nested segment that fails never fails its field (see [Term protection](#term-protection)). An unsupported language pair raises `ValueError`.

## Wiring into `bsdb normalize`

Normalize translates in two phases on one `CachedTranslator` (one cache, one `--max-chars` budget). See [normalization.md](normalization.md#texts-phase-2).

1. Names, unprotected. `normalize_tree` collects the card names, product names and families that have no English name (families with a glossary `en` and names printed by batspi are kept) and makes one batched `translate` call, ordered families, names, products and sorted by Japanese text. `normalize.translation.apply_translations` maps the results onto the fields: `machine` sets the text with source and status `machine`; `failed` and `pending` leave `en = None` with that status.
2. Texts, protected. `cli.py` wraps the same translator with `factory.protected(base, config)`, where the config comes from the glossaries and the phase 1 card name map. One deduplicated call sends the fusion and summon conditions, then the effect texts, then the flavor texts, each sorted by Japanese text.

A second run is served by the cache and makes no engine call.

## Engine choice

- With the three model files present in `BSDB_MT_MODEL_DIR` and `ctranslate2` and `sentencepiece` importable: `CachedTranslator(QuickMTTranslator, TranslationCache)`, engine name `quickmt-ja-en`. This is what `make_translator(settings)` returns and what the names use.
- For the texts, `protected(base, config)` (`factory.py`) returns `ProtectedTranslator(base, ...)`, engine name `quickmt-ja-en+prot3`. `make_translator(settings, protect=config)` does both steps in one call.
- Otherwise a bare `NullTranslator`, with one INFO line saying why (model files missing, or run `uv sync --group mt`). It reads no cache and creates no file, so CI stays offline and deterministic. `protected()` returns a `NullTranslator` unchanged, so nothing is wrapped and nothing is sent.

## Cache

- File: `BSDB_TRANSLATION_CACHE_PATH`, default `data/cache/translations.sqlite` (git-ignored through `/data/cache/`).
- Table `translations(engine, src, tgt, sha256, source_text, translated_text, created_at)`, primary key `(engine, src, tgt, sha256)`, `PRAGMA user_version = 1`.
- A lookup also compares `source_text`, so a hash collision counts as a miss.
- Each chunk of 50 texts is committed on its own, so a killed run keeps what it already translated. `sqlite3` errors propagate: the cache is a local file, not an engine.
- The file is created on the first write, not on construction.

## Character budget

`CachedTranslator(max_chars=N)` caps the characters sent to the engine over its lifetime (`None` means no limit):

1. Duplicate texts are removed, then the cache is checked. Cache hits are free, even with a budget of 0.
2. Misses are counted in input order. A text that would exceed the budget comes back `pending`, and a later shorter text can still fit.

Each call logs one INFO line, `engine= hits= sent= chars= pending= failed=`. Texts are never logged at INFO. `bsdb normalize --max-chars N` sets this budget (0 means cache only).

## quickmt engine

The engine ([#102](https://github.com/AleFire99/BS_Database/issues/102)) runs the [quickmt ja-en](https://huggingface.co/quickmt/quickmt-ja-en) model offline on the CPU, through CTranslate2 and SentencePiece called directly (the `quickmt` package itself is not used).

- Name `quickmt-ja-en`, part of the cache key. A new model, beam size or compute type needs a new name so stale translations are never reused.
- Only `jp` to `en`; any other pair raises `ValueError`.
- Deterministic decoding: beam size 5, one hypothesis, no sampling, one inference thread. Compute type `int8` (a constructor argument, not a setting). Texts go in batches of 32.
- The model loads on the first non-empty call. SentencePiece encodes to pieces without BOS/EOS, `translate_batch` runs, and the target SentencePiece model decodes.
- Nothing raises on engine errors. A load failure (missing or corrupt model, missing library) logs one WARNING and marks every text `failed`. A batch exception, a wrong number of hypotheses, an empty output or a hypothesis that reaches the decoding limit (256 tokens, truncated) marks only that batch (or text) `failed`. Blank text is `pending`.
- The libraries are typed with small private protocols and loaded with `importlib`, so mypy and CI do not need them.

### Setup

The libraries live in the optional uv group `mt`, which CI never installs:

```bash
uv sync --group mt
uvx --from huggingface_hub hf download quickmt/quickmt-ja-en --exclude "eole-model/*" --local-dir data/models/quickmt-ja-en
```

About 410 MB. The flags `--exclude` and `--local-dir` were checked against `hf download --help`. The files `model.bin`, `src.spm.model` and `tgt.spm.model` must end up in `BSDB_MT_MODEL_DIR` (default `data/models/quickmt-ja-en`, git-ignored). Tests never download the model and never read a local one.

## Term protection

[ADR 0012](../adr/0012-english-text-term-protection-and-provenance.md), [#156](https://github.com/AleFire99/BS_Database/issues/156). `make_translator(settings, protect=ProtectionConfig(resolver, glyphs))` returns `ProtectedTranslator(CachedTranslator(QuickMTTranslator))`. Without `protect` nothing changes.

```mermaid
flowchart TD
    A["field text_jp"] --> B["split on newline, mask spans per line"]
    B --> C["plan parameter spans: nested JP segments"]
    C --> D["one batch: lines and nested segments"]
    D --> E["CachedTranslator: cache, then engine"]
    E --> F{"valid? same tokens, no residue"}
    F -->|yes| H["restore spans with the resolver"]
    F -->|"no, several sentences"| G["split after 。 and retry as a second batch"]
    G --> F2{"valid?"}
    F2 -->|yes| H
    F2 -->|no| X["field failed, English NULL"]
    F -->|"no, one sentence"| X
    H --> I{"identical-text rule"}
    I -->|"same as source or no Latin letter"| X
    I -->|ok| J["field machine, rejoin lines"]
```

The `CachedTranslator` sequence above is the layer below this flow. A nested segment that is bad or pending keeps its Japanese and never fails the field.

- Per field: split on `\n`, mask each line (`【…】`, `《…》`, `〔…〕`, `『…』`, `「…」`, `系統：`, runs of two or more symbol glyphs become `<k0/>`, numbered per line), send all lines of all texts as one batch, validate, restore, rejoin.
- A line is valid when the token multiset equals the one sent (order is free) and no marker residue is left. Quotes the model puts around a token (`"<k0/>"`, `「<k0/>」`) are always stripped, since the English is rendered with the source brackets, but only symmetric pairs. Tokens are lowercase only: `<K0/>` fails.
- Restore keeps the source brackets around the English (`【Double Symbol】`). `「…」` is the family English, else the card name map, else the romanised Japanese, only for name-like text (no `。`, no space, no hiragana, at most 20 characters; a real card name with hiragana is in the card name map). An unknown hiragana name (for example a name whose machine translation failed) is therefore translated as rule text, not romanised and counted as unresolved (`pykakasi` from the `mt` group, imported lazily; the `romanise` argument of `GlossaryResolver` is injectable, default identity). A `「…」` that is not name-like (a sentence, spaces, too long) is one nested segment translated inside its `「」` (protection version 3, [#159](https://github.com/AleFire99/BS_Database/issues/159)); a nested segment that fails keeps its Japanese and counts as unresolved. A span the glossaries do not know keeps its Japanese: the field does not fail, and the INFO line counts them (`unresolved=`; the fallback part of this count is approximate).
- Retry: a bad line with several sentences is split after each `。` and the sentences are translated in one second batch (decoding is deterministic, so repeating the same input would change nothing). `。` inside a bracket span is never a boundary. A single sentence fails at once. A line that still fails makes the whole field `failed`, never partial text.
- The engine name is `quickmt-ja-en+prot3` (`PROTECTION_VERSION`); bump it on any rule change. The cache sits below protection and stores engine output per masked line, so glossary or name-map edits apply without re-translating.
- Parameter spans ([#167](https://github.com/AleFire99/BS_Database/issues/167)): a `【…】`, `《…》` or `〔…〕` span the glossaries do not know whole is parsed by `plan_span` into a template with slots and nested JP segments (`【Mirage: Cost 4(Purple 2 Blue 1) ({0})】` plus `このカードは手札からセットできる`). The head `X` of `X：args` renders from the keyword, card type or timing English (never hand-written); an unknown head keeps the span in Japanese, except `〔…〕`, which is translated whole as one nested segment inside its brackets. Arguments, first match wins: a number is kept; `コストN(M)` is `Cost N(M)` (`M` a number or a glyph run such as `紫2青1`); a slash list of colours is the colour English joined by `/`; a `「…」` or a slash list of bare names goes through the name rule only under the head `チーム` (the only head of the 14 with a bare slash list that holds names, measured on the full scrape; other lists such as `転召：ボイド/トラッシュ` are nested segments); romanised fallbacks are counted; anything else is a nested segment, and a trailing `(…)` group is rendered `(text)`. A bare `コストN(M)` without a head is `Cost N(M)`. A span cut by the non-nesting regex (`【バースト：相手の【神技】…】`) keeps its unbalanced argument in Japanese with the head resolved.
- Nested segments join the same first engine batch as the lines (one engine call), are masked, validated and restored like lines (spans inside them resolve by the plain rules, depth 1), deduplicated by text and cached below protection on their masked text. A nested result loses its trailing `.`. A nested segment that is bad or pending keeps its Japanese, counts as `unresolved` and never fails the field. Terms inside nested rule text are not protected unless they are spans.
- Identical-text rule: a field is `failed` when its source has kana or kanji and the result equals the source or has no Latin letter (an untranslated field must not look translated). Sources with no kana or kanji (`WILLE`) legitimately come back as they were.
- `pykakasi` is GPL-3.0-or-later; see the release epic [#14](https://github.com/AleFire99/BS_Database/issues/14).

The measured quality of the full-corpus run and the review of a 200-row sample are in [../translation/quality-v0.6.0.md](../translation/quality-v0.6.0.md).

## Third-party models

| Model | URL | Licence |
| --- | --- | --- |
| quickmt ja-en | <https://huggingface.co/quickmt/quickmt-ja-en> | CC-BY-4.0 |

Released English names can include output of this model. The credit in the release notes and the database `meta` is tracked in [#14](https://github.com/AleFire99/BS_Database/issues/14).
