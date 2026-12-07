# Contributing

This repo follows an issue-driven gitflow with two human approval gates. Claude Code sessions run it through the global `wf-*` skills from the private `claude-workflow` repo; humans follow the same rules by hand. The machine-readable configuration is in [`.github/workflow.yml`](.github/workflow.yml).

## Principles

1. **No work without an issue.** Every epic is a detailed macro issue; its work is split into native GitHub sub-issues.
2. **The owner decides at two gates.** 🛑 A approves an epic's plan and 🛑 D a merge into `dev` or `main`, and both are recorded on the issue. Between them the agent works on its own, CI is the check, and it asks the owner only real decisions.
3. **Small, verifiable steps.** Bite-sized Conventional Commits, and every PR is linked to the issue it closes.
4. **Everything is traced** on the [Project board](https://github.com/users/AleFire99/projects/3): epic analyses, gate decisions and status handoffs are issue comments, and each task's decisions and test evidence are in its PR.
5. **Docs move with code.** Markdown and mermaid diagrams are updated in the same PR, and decisions are recorded as ADRs in [`docs/adr/`](docs/adr/README.md).
6. **Python means uv only.** Never use pip, venv, poetry or pipenv.

## Branches

| Branch | From | Into | Merge |
| --- | --- | --- | --- |
| `main` | — | — | Production. Only `release/*` and `hotfix/*` PRs land here, and each merge is tagged `vX.Y.Z`. |
| `dev` | `main` | — | Integration. Only `feature/*`, `release/*` and `hotfix/*` PRs land here. |
| `feature/<epic#>-<slug>` | `dev` | `dev` | Merge commit (Gate D) |
| `task/<sub#>-<slug>` | parent feature branch | parent feature branch | Squash; the PR title becomes the commit |
| `release/X.Y.Z` | `dev` | `main`, then back-merged to `dev` | Merge commit |
| `hotfix/<#>-<slug>` | `main` | `main` and `dev` | Merge commit |

Task branches use `task/`, not a nested `feature/<epic>/<task>` name, because Git cannot hold both `feature/x` and `feature/x/y` as refs. `main` and `dev` are protected by GitHub rulesets: a PR is required, the required checks must be green, and force-pushes and deletion are blocked. Locally, the `git-guard` hook blocks commits and pushes on them.

**Merging into `dev`:**

- If a feature branch is built from squashed `task/` PRs, merge it with a **merge commit**, so `dev` keeps one commit per sub-issue.
- If a feature branch holds raw working commits (no `task/` branches, as with the bootstrap epic or small standalone work), **squash** it, and list the changes per sub-issue in the PR body.
- `Closes #n` only auto-closes issues on merges into `main`, the default branch. After merging into `feature/*` or `dev`, close the issues explicitly.

```mermaid
gitGraph
    commit id: "v0.1.0" tag: "v0.1.0"
    branch dev
    checkout dev
    branch feature/8-data-model
    checkout feature/8-data-model
    branch task/15-adr-sqlite
    checkout task/15-adr-sqlite
    commit id: "docs(adr): sqlite"
    commit id: "docs: compare"
    checkout feature/8-data-model
    merge task/15-adr-sqlite id: "squash #15"
    branch task/16-schema
    checkout task/16-schema
    commit id: "feat(db): ddl"
    commit id: "test(db): ddl"
    checkout feature/8-data-model
    merge task/16-schema id: "squash #16"
    checkout dev
    merge feature/8-data-model id: "Closes #8"
    branch release/0.2.0
    checkout release/0.2.0
    commit id: "chore(release)"
    checkout main
    merge release/0.2.0 tag: "v0.2.0"
    checkout dev
    merge release/0.2.0 id: "back-merge"
```

## Lifecycle and human gates

One agent chat usually handles one epic. The agent analyses it and the owner approves the plan (Gate A). The agent then works through every sub-issue on its own: it branches, implements, verifies, opens the PR into the feature branch and squash-merges it when CI is green. It stops only for a real decision the plan did not settle, or for an outward-facing action the epic did not cover. The owner approves the merge into `dev` (Gate D).

```mermaid
flowchart TD
    classDef gate fill:#fde2e1,stroke:#c0392b,stroke-width:2px,color:#000
    classDef agent fill:#e3f0fb,stroke:#2e86c1,color:#000
    classDef git fill:#e8f6e9,stroke:#27ae60,color:#000
    classDef term fill:#eee,stroke:#555,color:#000

    BL([Epic in Backlog]):::term --> AN[Analysis comment<br/>breakdown + open decisions]:::agent
    AN --> GA{{"🛑 Gate A<br/>Epic plan approval"}}:::gate
    GA -- changes requested --> AN
    GA -- approved --> SUB[Create sub-issues<br/>+ add to Project]:::agent
    SUB --> FB[Create feature/epic-slug<br/>from dev]:::git
    FB --> NEXT{Open sub-issues left?}

    subgraph TASK ["Per sub-issue (repeats)"]
        direction TB
        TBR[Create task/sub-slug<br/>from feature branch]:::git
        TBR --> IMPL[Bite-sized Conventional Commits<br/>+ local lint and tests]:::agent
        IMPL --> VER[Agent verifies<br/>optional wf-reviewer]:::agent
        VER --> PR[Open PR to feature branch<br/>Closes #sub]:::git
        PR --> CI{CI green?}
        CI -- no --> IMPL
        CI -- yes --> SQ[Squash-merge<br/>sub-issue closed]:::git
    end

    NEXT -- yes --> TBR
    SQ --> NEXT
    NEXT -- no --> GD{{"🛑 Gate D<br/>Epic to dev approval"}}:::gate
    GD -- changes requested --> TBR
    GD -- approved --> MD[PR feature to dev<br/>merge commit · Closes #epic]:::git
    MD --> DONE([Epic Done]):::term
    DONE -. enough on dev .-> REL[release/X.Y.Z to main<br/>🛑 approval · tag · back-merge]:::git
```

| Gate | When | What the owner sees | Board column |
| --- | --- | --- | --- |
| 🛑 A | after the epic analysis | current state, proposed sub-issues, open decisions | Plan Review |
| 🛑 D | before a feature→`dev` merge or any PR into `main` | sub-issue summary, changelog, breaking changes | Impl Review |

How a gate works:

1. The agent posts the artefact as an issue comment ending with a 🛑 block, adds the `status:awaiting-approval` label and moves the card.
2. It stops and asks the owner in chat.
3. The decision is recorded as a comment: ✅ approved or 🔁 changes requested. The owner can also comment `/approve <gate>` or `/changes <text>` on GitHub.

An approval covers one gate on one issue for one iteration. It is never assumed and never carried over. Older issues may still show Gate B and C comments from before the lean flow (2026-12-05).

### Board status

```mermaid
stateDiagram-v2
    [*] --> Backlog
    Backlog --> Ready: detailed
    Ready --> PlanReview: epic analysis posted
    PlanReview --> PlanReview: changes requested
    PlanReview --> InProgress: Gate A approved
    Ready --> InProgress: sub-issue started
    InProgress --> InReview: task PR opened
    InProgress --> ImplReview: epic ready for Gate D
    ImplReview --> InProgress: iterate
    ImplReview --> InReview: approved, PR opened
    InReview --> InProgress: CI red or review comments
    InReview --> Done: merged
    Done --> [*]
```

## Who does what

| Role | Responsibilities |
| --- | --- |
| Owner (human) | Approves epic plans (Gate A) and merges into `dev`/`main` (Gate D), answers real decisions, accepts ADRs, triggers releases |
| Orchestrator (the Opus chat) | Runs the sub-issues between the gates: writes briefs, verifies subagent output, opens and merges task PRs on green CI, records gates and status on GitHub |
| `wf-*` subagents | Haiku: `wf-explorer`, `wf-gh-clerk`, `wf-ci-doctor`. Sonnet: `wf-analyst`, `wf-implementer`, `wf-test-writer`, `wf-reviewer`, `wf-docs-writer`. They do bounded work from self-contained briefs and never cross a gate. |

Each analysis or gate comment, and each PR body, notes which agents produced the work.

## Issues

Use the issue forms: **Epic**, **Task** (always has a parent epic), **Bug** and **Spike** (research that ends in an ADR). Labels:

- `type:*`: epic, task, bug, spike, docs, ci, data-error
- `area:*`: scraper, translation, db, images, docs, infra, web
- `priority:P0`–`P3`
- `status:*`: blocked, needs-info, awaiting-approval

### Reporting a data error

Use the **Data error** form for a wrong value, a bad translation, a missing image or a gap in a set. It adds the `type:data-error` label; triage adds the area. The review browser ([ADR 0013](docs/adr/0013-static-review-browser.md)) opens the form pre-filled through a link of this shape:

```text
https://github.com/AleFire99/BS_Database/issues/new?template=data-error.yml&title=Data+error%3A+BS72-007&number=BS72-007&card=...&url=...&finding=Q041&what=...
```

The query keys are the form's field ids: `number`, `card`, `url`, `finding`, `what` and `expected`. Keep them stable, because the page builds the link from them. Values are URL-encoded, and the whole link should stay under about 8,000 characters.

### Milestones

A milestone is a release target named `vX.Y.Z`; its description gives the release theme. An epic and all its sub-issues share the epic's milestone (`wf-subissue add` copies it), standalone bugs and spikes get the milestone of the release that will ship them, and an issue without a milestone is unscheduled. Milestones group work by *when it ships*; epics group it by topic. The owner decides which milestone an epic targets.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), checked by commitlint in CI and by a pre-commit `commit-msg` hook:

```text
feat(scraper): parse reduction symbols from batspi card pages

Explain *why* when it is not obvious.

Refs #10
```

Types: `feat` `fix` `docs` `refactor` `test` `ci` `chore` `build` `perf` `style` `revert` `data`. Make one logical change per commit, and keep every commit green.

## Pull requests

- The title is a Conventional Commit. It becomes the squash commit.
- The body follows the template and must contain `Closes #<n>` and a link to the approval: the epic's Gate A for task PRs, Gate D for feature, release and hotfix PRs.
- `pr-lint` enforces which branch may target which base: `task/*` → `feature/*`; `feature/*`, `release/*`, `hotfix/*` and `dependabot/*` → `dev`; only `release/*` or `hotfix/*` → `main`.
- Required checks: `lint-test`, `db-build` (the fixture database build, see [build.md](docs/architecture/build.md#in-ci)), `docs`, `pr-lint`, `commitlint`.

## Local setup

```bash
uv sync                                    # creates .venv from uv.lock
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
uv run pre-commit run --all-files          # ruff, uv-lock, markdownlint, whitespace, …
uv run pytest
uv run bsdb --help                         # dev loop: run the CLI from the working tree
```

Add dependencies with `uv add <pkg>` (or `uv add --dev <pkg>` for dev tools) and commit `uv.lock`.

## Adding a glossary entry

Glossaries are CSV files in `data/glossary/` (see [ADR 0008](docs/adr/0008-normalization-and-translation.md)).

1. Pick the file: `colors`, `symbols`, `card_types`, `rarities`, `variants`, `product_types`, `timings`, `card_classes`, `product_code_prefixes`, `product_name_keywords`, `keywords` or `families`.
2. Add one row. `jp` must be exactly what the parser emits. Do not pad with spaces.
3. Keep rows sorted by `code` (families: by `code`, then `jp`). Do not duplicate a `jp` or a `code`.
4. Fill `en` for closed kinds. Mark a guessed English name in `notes` as `provisional`. A name taken from the fandom wiki carries `notes` = `fandom: <title>`.
5. Legacy English family names go in `family_legacy_en.csv`. Fill `jp` with a name that exists in `families.csv`.
6. Run `uv run pytest tests/test_glossary.py tests/test_glossary_seed.py`. The loader lists every violation as `<file>:<line>: <rule>`.

Family and keyword codes are lowercase ASCII slugs, unique and sorted. Use the romaji of the Japanese name when it is known (`kijuu`, `gattai_chu`). Otherwise use a slug of the English name (`a_laws`, `aeon_arcana`). Existing codes are never renamed. `product_code_prefixes.csv` (`prefix,code,notes`) maps a product-code prefix to a `product_types` code: prefixes are unique and sorted, and the code must exist in `product_types.csv`. The longest matching prefix wins ([normalization](docs/architecture/normalization.md#rules)). `product_name_keywords.csv` (`keyword,code,notes`) types products that have no product code (or no matching prefix) by a substring of the Japanese product name: keywords are unique and sorted, the code must exist in `product_types.csv`, matching is NFKC and the **longest** keyword wins. Check a new keyword against the real product names first (`bsdb glossary review` lists the untyped ones in *Untyped products*), and add a longer keyword when a short one mistypes a product.

**Timings and card classes** ([ADR 0012](docs/adr/0012-english-text-term-protection-and-provenance.md), #155). `timings.csv` has one row per timing string: the `timing_jp` values and the timing-like `『…』` spans that only occur inside effect text (`notes` = `in-text only`; 21 come from the review and `『ブロックできない』` was added by hand, because the review's suffix filter does not list it). `jp` and `en` both keep the source `『』`. The English follows one pattern: `『When this Spirit is summoned』`, `『When this Spirit attacks or blocks』` (a slash list reads `A or B`, three items `A, B or C`; a subject list `Spirit or Ultimate`), `『When this Spirit is destroyed by your opponent』`, `『During your Attack Step』`, `『During either player's Attack Step』`, `『At the start of your opponent's Main Step』`, `『After you activate a Burst』`, `『While attacking』`. Use the vocabulary of `keywords.csv` (Advent, Manifest, Rebirth, Soul Burst, Mirage), capitalise Spirit, Brave, Ultimate, Nexus, Mirage, Burst and the step names, and keep the rest in sentence case. The code is the ASCII slug of the English. `card_classes.csv` maps `card_class_jp` (`契約` is Contract, `トークン` is Token) and is separate from `card_types`. Both kinds are **closed**: `en` is required and the file needs at least one row. A new timing must be curated before it can be looked up; mark a doubtful English as `provisional`.

**Bare effect spans** (#172). `keywords.csv` also holds the bare `【…】` names that appear in effect text and are not parameter keywords: fandom keywords (`アクセル`), the `タイプ：` words (`歌`, `華`, `幻魂`) and team or set names (`アブソリューツ`). A name taken from the fandom wiki carries `fandom: <title>`; a drafted English reading is marked `provisional` (team names: `provisional: team name`) until an official name is known. Team names are English readings of the katakana, so they are provisional, and they also apply inside `【チーム：…】` lists (a curated row wins over the romanisation). List the spans still unresolved with `uv run python tests/tools/unresolved_spans.py [--min-uses 5] [--fandom data/review/fandom_names.json]`; the second option prints a ready-to-paste draft for the fandom matches.

### Curating with the review command

1. Run `bsdb scrape` and `bsdb normalize`, so `data/normalized/` is current.
2. Run `uv run bsdb glossary review --legacy-db <path to the v0.1.0 battle_spirits.db> [--out DIR]`. The output is `data/review/review.md`, `families.csv`, `keywords.csv`, `family_legacy_en.csv`, `timings.csv` and `card_classes.csv`. Nothing in `data/glossary/` changes.
3. Read `review.md` (families, keywords, timings, card classes, `no_split` candidates, product-code prefixes, untyped products, slug conflicts, legacy pairs). Agree the names with the owner.
4. Copy `families.csv` and `family_legacy_en.csv` together into `data/glossary/`. Fill missing codes and English names by hand, then re-sort `families.csv` and `keywords.csv` by `code` (the loader requires it).
5. Run the tests above and `bsdb normalize --strict`, then regenerate the goldens with `uv run python tests/tools/regen_normalized_goldens.py`.

## Running the translation

Without the model `bsdb normalize` is offline and writes no English machine text (CI runs this way). To translate:

1. `uv sync --group mt`, then download the model as in [translation.md](docs/architecture/translation.md#setup) (about 410 MB, into `data/models/quickmt-ja-en`).
2. `uv run bsdb normalize` (add `--max-chars N` to cap the characters sent to the engine; `0` means cache only). A full run takes about 25 minutes. Results are cached per string in `data/cache/translations.sqlite` and `failed` and `pending` are never cached, so an interrupted run resumes when you start it again.
3. Read the `Texts:` line and `_report.md` (see below). Keep `--strict` for the check: it fails above 2% `failed` texts.

The full procedure and the figures of the first run are in [translation/quality-v0.6.0.md](docs/translation/quality-v0.6.0.md). The quality tools run by hand on local data and are not part of CI:

- `uv run python tests/tools/sample_translations.py sample <db> --seed 161 --n 200 --out data/review/translation_sample.csv` draws the review sample; `score <csv> --report data/normalized/_report.json` checks the graded sheet against the bars.
- `uv run python tests/tools/unresolved_spans.py` lists the bracket spans no glossary resolves.
- `uv run python tests/tools/mt_spike.py` is the placeholder spike of #153 and is not needed for normal work.

When a rule of the term protection changes (masking, validation, segmentation), bump `PROTECTION_VERSION` in `src/bs_database/translate/protected.py`. It is part of the engine name `quickmt-ja-en+prot<N>`, so the cache never serves output of the old rules. See [translation.md](docs/architecture/translation.md#term-protection).

## Reading the normalize report

`bsdb normalize` writes `data/normalized/_report.md` (and the same data as `_report.json`) next to the pages.

- **Unmapped, closed**: a colour, symbol, card type, rarity, variant or product type with no glossary row. The page is not written. Add the row to the right CSV. Timings and card classes are closed kinds too; once normalize looks them up (#157) a missing one is reported the same way.
- **Unmapped, warnings**: a family or keyword with no glossary row. `--strict` fails on these. Add the row.
- **Uncurated**: a row exists but its `code` is empty. Not an error; fill the code (see the review command above).
- **Translation**: per category (families, names, products, effects, flavors, conditions) and the `texts` union, how many texts came from the glossary or batspi, and how many are `machine`, `pending` or `failed`, and `chars_to_translate`, the Japanese characters still to send to the engine. `pending` means no key, over the `--max-chars` budget or the null engine; `failed` means the engine errored. Both are retried on the next run.
- **Texts line** (stdout, #159): `Texts: M machine, P pending, F failed of N distinct` counts the effect, flavor and condition texts translated in the second phase. `--strict` fails when `F` is more than 2% of `N`; `pending` never fails. A real run takes about 30 minutes and can be interrupted: rerun it and the cache resumes.

Strict mode (`bsdb normalize --strict`) is checked in CI by `tests/test_normalize_strict.py`, with no translation model.

## Building the database

`uv run bsdb build [--out PATH] [--built-at ISO8601] [--strict]` writes a fresh SQLite file from `data/normalized/` and the glossary (no network; the raw-HTML cache is only read for page hashes). It prints the rows per table and a quality summary and writes `<db-stem>.build_report.json` and `.md` next to the database; quality errors (and warnings with `--strict`) fail the build and keep the old file. See [build](docs/architecture/build.md) for the rules, the severities and the report.

**Adding a quality rule.**

A rule is a read-only SQL query in `src/bs_database/build/quality/rules.py` (`RULES`): one row per violation, first column a short example, a stable `ORDER BY`. Pick the next free id of the severity range (`Q0xx` error, `Q03x` warning, `Q05x` info), measure it on the full data first (`uv run python` with `run_rules` on a built database), and add a failing case to `FAILING` in `tests/test_quality_rules.py` (a mutation of the clean data set in `tests/quality_support.py`); a meta-test fails when an id has none. A new loader warning kind needs an entry in `LOADER_KINDS` (`quality/loader.py`). Then regenerate the count golden and document the rule in the catalogue of [build](docs/architecture/build.md#quality-rules). After a change to the build, regenerate the count golden with `uv run python tests/tools/regen_build_goldens.py` and review the diff. To compare a build with the v0.1.0 database run `uv run python tests/tools/parity_report.py <legacy.db> <new.db> --out report.md`; it regenerates the body of [parity-v0.1.0](docs/data-model/parity-v0.1.0.md) below its hand-written header. A schema change is an edit of `src/bs_database/schema.sql` ([ADR 0011](docs/adr/0011-schema-sql-source-of-truth-without-migrations.md)) together with `docs/data-model/target-schema.md`; `tests/test_schema_sql.py` checks that they agree.

## Checking image links

`uv run bsdb images check --dry-run` prints the sample per `card/<dir>` and the time estimate without any request. `uv run bsdb images check [--sample N] [--size large|small|all] [--prefix DIR] [--seed N] [--out PATH]` then sends polite HEAD requests (about 10 s apart) to a stratified sample of the image URLs of `data/battle_spirits.db` and writes `data/images/check.json` (git-ignored). No image is downloaded. See [images](docs/architecture/images.md).

## Releases

SemVer, and a schema-breaking change bumps the major version. Cut `release/X.Y.Z` from `dev`, generate the CHANGELOG with `uvx git-cliff --tag vX.Y.Z`, pass Gate D, merge into `main`, tag it, publish a GitHub Release (the built database is attached as an asset), then back-merge into `dev`. The release's scope is its milestone: open issues in it are finished or moved before Gate D, and the release closes the milestone.
