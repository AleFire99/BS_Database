# Vendored sql.js

- Version: 1.17.0 (stock build, no local changes)
- Source: <https://registry.npmjs.org/sql.js/-/sql.js-1.17.0.tgz> (npm tarball of the official release <https://github.com/sql-js/sql.js/releases/tag/v1.17.0>)
- Tarball sha256: `0764479cba502816fe07510a9499a941899fe3bd71c51ccf56bb8a7afdc293bc`
- Tarball sha1 (matches the npm registry): `35abd41694e3e5688f729bf9ae5671dacc0f95c7`
- Files copied from `package/dist/` and `package/LICENSE`:

| File | sha256 |
| --- | --- |
| `sql-wasm.js` | `d6a9cc234ef1104c49d5c3756bc5c85e312213e9d072fdcdb4523089a51d0fcd` |
| `sql-wasm.wasm` | `6918fd54c1192011b85af0365a819411285bb5579b9ae6a7308778a1750a2765` |

`LICENSE` is the upstream file with one trailing newline added by the repository's end-of-file hook.

Verify with `sha256sum web/vendor/sql.js/sql-wasm.*`.

SQLite inside is 3.54.1, compiled with FTS3 only: there is no FTS5, so the page searches with `LIKE` on an in-memory text (ADR 0013, decision 5).
