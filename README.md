# BS_Database

[![Latest release](https://img.shields.io/github/v/release/AleFire99/BS_Database)](https://github.com/AleFire99/BS_Database/releases/latest)
[![CI](https://github.com/AleFire99/BS_Database/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/AleFire99/BS_Database/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)

A Battle Spirits (JP) card database builder: scrape card data and images from public sources, normalize and translate it, and load it into a SQLite database.

## Status

The `bs_database` package and `bsdb` CLI replace the legacy scripts (E2 restructure; legacy code is at tag `v0.1.0`). See the roadmap below. The current state is documented in [docs/](docs/README.md), starting with the [architecture overview](docs/architecture/overview.md).

## Roadmap

| Epic | Theme | Issue | Milestone |
| --- | --- | --- | --- |
| E1 | Governance bootstrap | [#1](https://github.com/AleFire99/BS_Database/issues/1) | [v0.1.0](https://github.com/AleFire99/BS_Database/milestone/1) |
| E2 | Restructure | [#7](https://github.com/AleFire99/BS_Database/issues/7) | [v0.2.0](https://github.com/AleFire99/BS_Database/milestone/2) |
| E3 | Data model | [#8](https://github.com/AleFire99/BS_Database/issues/8) | [v0.3.0](https://github.com/AleFire99/BS_Database/milestone/3) |
| E4 | Source analysis | [#9](https://github.com/AleFire99/BS_Database/issues/9) | [v0.3.0](https://github.com/AleFire99/BS_Database/milestone/3) |
| E5 | Scraper rewrite | [#10](https://github.com/AleFire99/BS_Database/issues/10) | [v0.4.0](https://github.com/AleFire99/BS_Database/milestone/4) |
| E6 | Normalization and translation | [#11](https://github.com/AleFire99/BS_Database/issues/11) | [v0.5.0](https://github.com/AleFire99/BS_Database/milestone/5) |
| E7 | DB build and validation | [#12](https://github.com/AleFire99/BS_Database/issues/12) | [v0.5.0](https://github.com/AleFire99/BS_Database/milestone/5) |
| E8 | Images | [#13](https://github.com/AleFire99/BS_Database/issues/13) | [v1.0.0](https://github.com/AleFire99/BS_Database/milestone/6) |
| E9 | Distribution | [#14](https://github.com/AleFire99/BS_Database/issues/14) | [v1.0.0](https://github.com/AleFire99/BS_Database/milestone/6) |

## Download

Each release ships the SQLite database with its build report and `SHA256SUMS`:

```bash
gh release download --repo AleFire99/BS_Database --dir bsdb
cd bsdb && sha256sum -c SHA256SUMS
```

How to verify, read and upgrade the database, and the attribution you must keep: [docs/consumers.md](docs/consumers.md).

## Quickstart

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
```

Run the CLI:

```bash
uv run bsdb --help
```

## Usage

Paths and URLs come from `BSDB_*` settings (see [Configuration](docs/configuration.md)).

| Command | Description |
| --- | --- |
| `bsdb [--log-level L] [--version]` | Global options; `--log-level` overrides `BSDB_LOG_LEVEL` |
| `bsdb scrape [--set TEXT]... [--refresh] [--max-age 30d] [--limit N]` | Crawl batspi.com politely (cached, rate-limited, resumable) into `data/parsed/batspi/`; prints a run report. See [scraper](docs/architecture/scraper.md) |
| `bsdb normalize` | Map `data/parsed` to `data/normalized` with the glossary codes; non-destructive. See [normalization](docs/architecture/normalization.md) |
| `bsdb build [--out PATH] [--built-at ISO8601]` | Build a fresh SQLite database from `data/normalized` and the glossary (one transaction, atomic replace, warnings printed). See [build](docs/architecture/build.md) |

The target run is `scrape`, `normalize`, `build`. `scrape` writes parsed JSON per card page; `normalize` turns it into coded records; `build` loads those into SQLite. A crawl takes several runs (request budget per run): run `bsdb scrape` again to continue.

## Documentation

- [Contributing](CONTRIBUTING.md)
- [Docs index](docs/README.md)
- [Configuration](docs/configuration.md)

## Site

[alefire99.github.io/BS_Database](https://alefire99.github.io/BS_Database/) is the BS Database site, a static page to browse and check the built database. It is part of the product ([ADR 0018](docs/adr/0018-site-is-product-front-end.md)) and is not indexed by search engines. The attribution and the fan-project notice in the page footer apply. It is also a deckbuilder: decks stay in your browser, are checked in the page with the rules of `bsdb deck validate`, and export to and import from the same `.toml` file. Details: [the site](docs/architecture/web.md).

## Related projects

- [BSS_app](https://github.com/AleFire99/BSS_app): Battle Spirits Saga companion app.

## Attribution

Glossary names proposed from the [Battle Spirits fandom wiki](https://battle-spirits.fandom.com) (CC-BY-SA), see [docs/sources/fandom.md](docs/sources/fandom.md) and [ADR 0009](docs/adr/0009-fandom-api-glossary-names.md).

## License

The code is licensed under the [GNU General Public License v3.0 or later](LICENSE) (`GPL-3.0-or-later`).

No licence is granted for the card data in the database: card names, texts and values are compiled from [batspi.com](https://batspi.com/), and the rights belong to BANDAI / SUNRISE and their respective holders. Redistribution follows the attribution, fan-project notice and takedown route in [docs/sources/policy.md §4](docs/sources/policy.md#4-redistribution-and-attribution); see [ADR 0016](docs/adr/0016-release-versioning-and-licensing.md).
