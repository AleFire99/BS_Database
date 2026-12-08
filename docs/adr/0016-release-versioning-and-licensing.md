# 0016. Release assets, schema 1.0.0 and licensing

- Status: Proposed
- Date: 2026-12-08

## Context

Epic [#14](https://github.com/AleFire99/BS_Database/issues/14) turns the database into a release that people can download and trust for v1.0.0. Some of this already exists:

- [ADR 0003](0003-naming-and-schema-versioning.md) defines the schema SemVer, `PRAGMA user_version` and the `schema_meta` row.
- `cliff.toml` and `/wf-release` write the CHANGELOG.
- v0.5.0 and v0.6.0 attached `battle_spirits.db` and its build report by hand.

Four things are missing:

- **Checksums.** The release has none.
- **A version check.** Nothing checks that the file's `data_version` matches the tag.
- **A licence.** The README says "License: TBD" and there is no `LICENSE` file.
- **A stable schema.** The schema is still 0.x, so consumers have no stable contract.

The real database cannot be built in CI. The repository tracks only `data/glossary`, and the scraped and normalized data stay on the maintainer's machine. CI builds only the fixture database (`db-build`).

On licensing:

- The optional `mt` dependency group includes pykakasi, which is GPL-3.0-or-later (#156). The owner accepted it on 2026-11-28.
- batspi.com grants no licence for its content ([ADR 0006](0006-scraping-and-redistribution-policy.md), [policy.md §4](../sources/policy.md#4-redistribution-and-attribution)).
- The machine-translation model quickmt-ja-en is CC-BY-4.0 and must be credited (#102).

## Decision drivers

- Consumers must be able to verify a download and tell which schema and data they hold with one read.
- The release must not depend on CI having the data.
- A licence must be compatible with the GPL dependency.
- We must not claim rights over card text we do not hold.

## Options considered

1. Schema version at v1.0.0:
   - **1.0.0.** The schema contract becomes stable, and ADR 0003's rules (major = breaking) bind from now on. Later renames cost a major bump.
   - Keep 0.x. Breaking changes stay cheap, but consumers get no stability promise from a "1.0.0" release.
2. Where the release database is built:
   - **Locally, with a command that builds, stamps, verifies and checksums.** It works with the data where it is.
   - In CI. That would need the data in the repo or in a private store, which is out of scope.
3. Code licence:
   - **GPL-3.0-or-later.** Compatible with pykakasi.
   - MIT or Apache-2.0. Permissive, but they mix awkwardly with a GPL runtime dependency in the `mt` group.
4. Data licence:
   - **None granted.** Ship the attribution, the fan-project notice and the takedown route only.
   - CC-BY-SA-4.0 on our own additions (glossary, translations). This splits the rights inside one file and adds terms for consumers to track.

## Decision

Owner decisions at Gate A of #14 (2026-12-08):

- **The schema is 1.0.0 at the v1.0.0 release** (`PRAGMA user_version = 10000`). From then on, ADR 0003's SemVer rules apply to every change. `schema_meta.data_version` is the release tag (for example `v1.0.0`).
- **Release assets.** Each release carries:
  - `battle_spirits.db`;
  - `battle_spirits.build_report.json` and `battle_spirits.build_report.md`;
  - `SHA256SUMS`, in the `sha256sum` format, covering the three files above.
- **The release is built locally** by one command (`bsdb release`, #216). It builds with the tag as `data_version`. Quality errors fail the build. Warnings do not fail it (the real data has known warnings), and the build report listing them is reviewed at the release Gate D. The command also refuses to finish unless `user_version`, `schema_version` and `data_version` match `schema.sql` and the tag. The same command verifies downloaded assets. CI runs it on the fixture data so the code path stays tested. Images are not shipped ([ADR 0015](0015-image-links-checked-by-sample-no-local-images.md)).
- **Code licence: GPL-3.0-or-later.** It is in the `LICENSE` file and in `pyproject.toml` (`license = "GPL-3.0-or-later"`).
- **No licence is granted for the card data.** Card names, texts and values are compiled from batspi.com, and the rights belong to BANDAI / SUNRISE and their respective holders. The database carries the attribution, the fan-project notice and the takedown route of policy.md §4. It also carries the quickmt-ja-en credit (CC-BY-4.0) in a `notices` table (#215). The release notes carry the same text.

## Consequences

- Consumers verify a download with `sha256sum -c SHA256SUMS` and check `PRAGMA user_version` and `schema_meta` before reading.
- Any later rename or removal in `schema.sql` is a major release (2.0.0), with the CHANGELOG as the upgrade note; there are still no migrations ([ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md)).
- The release depends on the maintainer's local data. The published assets and their build reports are the archival copies.
- Anyone who redistributes the database must keep the notices. A takedown removes the content from the next release.
- This is the project's position, not legal advice.

## Links

- Epic: [#14](https://github.com/AleFire99/BS_Database/issues/14); tasks [#214](https://github.com/AleFire99/BS_Database/issues/214), [#215](https://github.com/AleFire99/BS_Database/issues/215), [#216](https://github.com/AleFire99/BS_Database/issues/216), [#217](https://github.com/AleFire99/BS_Database/issues/217)
- [ADR 0003](0003-naming-and-schema-versioning.md), [ADR 0006](0006-scraping-and-redistribution-policy.md), [ADR 0011](0011-schema-sql-source-of-truth-without-migrations.md), [ADR 0015](0015-image-links-checked-by-sample-no-local-images.md)
