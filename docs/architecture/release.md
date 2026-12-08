# Release assets (`bsdb release`)

Implements the asset side of [ADR 0016](../adr/0016-release-versioning-and-licensing.md) (#216). The release is built locally from the scraped data, which is not in the repository, then attached to a GitHub release.

## What `/wf-release` does for this repo

1. Build and check the assets locally: `uv run bsdb release make vX.Y.Z` (writes `dist/release/`, which is git-ignored).
2. Review `dist/release/battle_spirits.build_report.md` at Gate D.
3. Create the release with the changelog section and `release-notes-extra.md` as notes:

   ```bash
   gh release create vX.Y.Z --notes-file <changelog section + release-notes-extra.md> \
     dist/release/battle_spirits.db dist/release/battle_spirits.build_report.* \
     dist/release/SHA256SUMS
   ```

4. Consumers download the assets and run `bsdb release verify <dir> --tag vX.Y.Z` (or `sha256sum -c SHA256SUMS`).

## Commands

| Command | Effect |
| --- | --- |
| `bsdb release make vX.Y.Z [--out dist/release] [--built-at ISO] [--force] [--strict]` | Builds with `data_version=vX.Y.Z` (quality errors fail the build; warnings are listed in the build report, which the owner reviews at Gate D, and fail only with `--strict`), checks the stamps and notices, writes `SHA256SUMS` and `release-notes-extra.md`. Exit 2 on a bad tag, 1 on a failed build or check. Refuses an existing `battle_spirits.db` in `--out` without `--force`. |
| `bsdb release verify <dir> [--tag vX.Y.Z]` | Re-hashes every file in `SHA256SUMS` and re-runs the stamp and notice checks. Needs only the downloaded files and the packaged `schema.sql`. |

## Checks

- `PRAGMA user_version` equals the value in `schema.sql`.
- `schema_meta.schema_version` equals the text derived from it.
- `schema_meta.data_version` equals the tag (on `verify`, only with `--tag`).
- `notices` has attribution and credit rows.

`SHA256SUMS` covers the database and both build reports in `sha256sum` format, sorted by file name. `release-notes-extra.md` (schema and data version, build time, row counts, verify snippet, attribution and credits) is not listed in it. With a fixed `--built-at` two runs give identical `SHA256SUMS`.

## Pipeline

```mermaid
flowchart LR
    data["Local data/normalized"] --> make["bsdb release make"]
    make --> build["Build (errors fail)"]
    build --> checks["Stamp and notice checks"]
    checks --> assets["db, build reports, SHA256SUMS, release notes"]
    assets --> gate["Gate D review"]
    gate --> gh["gh release create"]
    gh --> verify["Consumer: bsdb release verify"]
```

CI (`db-build`) runs `make` and `verify` on the fixture data and uploads `SHA256SUMS` and `release-notes-extra.md`.
