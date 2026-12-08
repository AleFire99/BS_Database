# Using the released database

For anyone who downloads the Battle Spirits database from a GitHub release and reads it from their own code. How the release is built is in [architecture/release.md](architecture/release.md); the policy is [ADR 0016](adr/0016-release-versioning-and-licensing.md).

## 1. Download

Every release from v1.0.0 on carries four assets:

| File | Content |
| --- | --- |
| `battle_spirits.db` | The SQLite database (about 36 MB) |
| `battle_spirits.build_report.md` / `.json` | Quality findings and row counts of the build |
| `SHA256SUMS` | SHA-256 checksums of the three files above |

With the [GitHub CLI](https://cli.github.com/):

```bash
gh release download v1.0.0 --repo AleFire99/BS_Database --dir bsdb-v1.0.0
```

Or with `curl`:

```bash
base=https://github.com/AleFire99/BS_Database/releases/download/v1.0.0
mkdir bsdb-v1.0.0 && cd bsdb-v1.0.0
for f in battle_spirits.db battle_spirits.build_report.md battle_spirits.build_report.json SHA256SUMS; do
  curl -fLO "$base/$f"
done
```

`gh release download AleFire99/BS_Database` without a tag gets the latest release.

## 2. Verify

In the download folder:

```bash
sha256sum -c SHA256SUMS
```

Every line must say `OK`. On macOS, use `shasum -a 256 -c SHA256SUMS`.

If you have this repository checked out, `bsdb release verify` also checks the version stamps and the notices inside the database:

```bash
uv run bsdb release verify bsdb-v1.0.0 --tag v1.0.0
# OK: schema 1.0.0, data v1.0.0, built ...
```

## 3. Check the version before reading

Each file records two versions:

- the **schema version**, which is the shape of the tables and follows SemVer;
- the **data version**, which is the release tag.

```bash
sqlite3 battle_spirits.db 'PRAGMA user_version'        # 10100 = schema 1.1.0
sqlite3 battle_spirits.db 'SELECT * FROM schema_meta'  # schema_version, data_version, built_at, source_snapshot, generator
```

`user_version` is `major * 10000 + minor * 100 + patch` ([ADR 0003](adr/0003-naming-and-schema-versioning.md#schema-versioning)). Check the major version in your code: the same major means your queries keep working, because minor releases only add tables or columns.

## 4. Schema and example queries

The full model, with ER diagrams and every column, is in [data-model/target-schema.md](data-model/target-schema.md). The main tables are:

- `cards`: one row per gameplay card ([ADR 0004](adr/0004-card-printing-identity.md));
- `card_numbers`: the printed numbers such as `BS01-001`, which point to their card;
- `printings`: one row per card number in a product;
- `products`: sets, decks and promos;
- `card_effects`: effect blocks, with Japanese and English text;
- `families`, `colors`, `symbols`, `keywords`, through junction tables;
- `card_faces`: links the two numbers of a flip card ([ADR 0014](adr/0014-flip-card-faces-linked-per-number.md));
- `formats`, `deck_rules`, `card_regulations` and the view `card_format_legality`: deck legality (see [section 5](#5-deck-legality)).

Columns ending in `_jp` hold the printed Japanese text, and those ending in `_en` the English. Most English is machine-translated; `en_source_id` and `en_status_id` record where each English text came from ([ADR 0012](adr/0012-english-text-term-protection-and-provenance.md)).

Look up a card by its number:

```sql
SELECT cn.number, c.name_jp, c.name_en, ct.name AS type, c.cost
FROM card_numbers cn
JOIN cards c ON c.id = cn.card_id
JOIN card_types ct ON ct.id = c.card_type_id
WHERE cn.number = 'BS01-001';
```

Get a card's effects in printed order:

```sql
SELECT e.position, e.timing_en, e.text_jp, e.text_en
FROM card_effects e
JOIN card_numbers cn ON cn.card_id = e.card_id
WHERE cn.number = 'BS01-X01'
ORDER BY e.position;
```

List the cards in a family:

```sql
SELECT cn.number, c.name_en
FROM cards c
JOIN card_families cf ON cf.card_id = c.id
JOIN families f ON f.id = cf.family_id
JOIN card_numbers cn ON cn.card_id = c.id
WHERE f.name_en = 'Ancient Dragon';
```

## 5. Deck legality

Since schema 1.1.0 ([ADR 0017](adr/0017-deck-regulation-and-format-legality.md); the rules themselves are in [rules/deck-construction.md](rules/deck-construction.md)) the database says which cards are banned or limited and how many copies a deck may hold.

- `formats`: `standard` and `eternal`. `deck_rules`: deck size and the default copy limit (40 cards minimum, 3 copies) per format.
- `card_regulations`: one row per deck name key, format and source. `status` is `banned`, `limited` or `unlimited`; `max_copies` is the limit (NULL for unlimited). `source` is `type_mark` (the mark in the card's type line on batspi) or `card_text` (a card whose own text overrides the limit). `as_of` is the crawl date of that fact.
- `card_format_legality` (view): one row per card and format with `legal` (0 or 1) and `max_copies` (NULL means any number). The type mark wins over the card text. Always read legality from this view, not from the raw rows.

There is one banned and restricted list for both formats, so the two formats differ only in which cards are allowed. **Standard** needs a printing with a letter block icon (`printings.block_icon`); this approximates "newest printing" ([ADR 0017](adr/0017-deck-regulation-and-format-legality.md)), so it is not an official card pool. **Eternal** allows every card that is not banned.

Copies are counted per `cards.deck_name_key`, not per card number: it is `name_jp`, and for a flip card the two faces joined as `<front>／<back>`, so a flip pair counts as one name. Names that differ by a bracketed suffix such as `［n］` are distinct names.

Legality and copy limit of a card by number, in both formats:

```sql
SELECT cn.number, c.name_en, l.format_code, l.legal, l.max_copies
FROM card_numbers cn
JOIN cards c ON c.id = cn.card_id
JOIN card_format_legality l ON l.card_id = c.id
WHERE cn.number = 'BS01-001'
ORDER BY l.format_code;
```

```text
BS01-001|Goradon|eternal|1|3
BS01-001|Goradon|standard|0|3
```

All banned cards (74 in the November 2026 build, the same in both formats):

```sql
SELECT DISTINCT c.name_jp, c.name_en
FROM cards c
JOIN card_format_legality l ON l.card_id = c.id
WHERE l.format_code = 'eternal' AND l.legal = 0
ORDER BY c.name_jp;
```

Cards legal in Standard (91 in the same build):

```sql
SELECT cn.number, c.name_en
FROM card_format_legality l
JOIN cards c ON c.id = l.card_id
JOIN card_numbers cn ON cn.card_id = c.id
WHERE l.format_code = 'standard' AND l.legal = 1;
```

Names whose own text overrides the copy limit (10 limited and 26 unlimited names per format in that build):

```sql
SELECT r.deck_name_key, r.status, r.max_copies
FROM card_regulations r
JOIN formats f ON f.id = r.format_id
WHERE r.source = 'card_text' AND f.code = 'eternal'
ORDER BY r.status, r.deck_name_key;
```

```text
ジンクス|limited|29
デ・リーパーADR-02 サーチャー|limited|20
ドードーマギア|limited|5
```

**How current is it.** The regulation mirrors the marks that batspi showed on its card pages when they were crawled; the build report records the range as `regulations.as_of_min` and `as_of_max`. It can lag behind the official list, which is the reference for tournaments (see [rules/deck-construction.md](rules/deck-construction.md)). The official site is not a data source, so check it before a tournament.

To check a whole deck against these tables with a file, use `bsdb deck validate` ([architecture/deck.md](architecture/deck.md)).

## The site

The BS Database site ([alefire99.github.io/BS_Database](https://alefire99.github.io/BS_Database/)) reads this same database in the browser. Besides browsing, it is a deckbuilder: the decks stay in your browser (`localStorage`), nothing is uploaded, and the editor shows the same legality result as `bsdb deck validate`. A deck exports as a `.toml` file that `bsdb deck validate` accepts, and the site imports such files ([architecture/web.md](architecture/web.md)).

## 6. Images

The database has no image files, only links to batspi.com in `printing_images.source_url`. `image_sizes.code` is either `large` or `small`. The images are not ours to redistribute ([ADR 0006](adr/0006-scraping-and-redistribution-policy.md)); only a sample of the links is checked before a release ([ADR 0015](adr/0015-image-links-checked-by-sample-no-local-images.md)). If you show the images, load them from batspi.com, sparingly, and cache them on the client.

```sql
SELECT p.code AS product, pi.source_url
FROM printing_images pi
JOIN image_sizes s ON s.id = pi.image_size_id
JOIN printings pr ON pr.id = pi.printing_id
JOIN products p ON p.id = pr.product_id
JOIN card_numbers cn ON cn.id = pr.card_number_id
WHERE cn.number = 'BS01-001' AND s.code = 'large';
```

## 7. Attribution: what you must keep

No licence is granted for the card data. The card names, texts and values belong to BANDAI / SUNRISE and their respective holders. The code is GPL-3.0-or-later. If you show or redistribute the data, keep the texts of the `notices` table with it: the batspi attribution and fan-project notice, the credit for the quickmt-ja-en translation model (CC-BY-4.0), and the takedown route.

```sql
SELECT kind, text FROM notices ORDER BY id;
```

The policy is in [sources/policy.md §4](sources/policy.md#4-redistribution-and-attribution).

## 8. Upgrading

- There are no migrations ([ADR 0011](adr/0011-schema-sql-source-of-truth-without-migrations.md)). To upgrade, download the new release and replace the file.
- Do not keep your own data in this file. Store it in a separate database and attach it with `ATTACH DATABASE`, keyed by `card_numbers.number`. Row ids may change between releases; card numbers do not.
- A **major** schema bump (2.0.0) means a breaking rename or removal. Read the release's CHANGELOG section before you upgrade.
- A **minor** bump adds tables or columns (1.1.0 added the deck legality tables and `cards.deck_name_key` to 1.0.0; queries written for 1.0.0 keep working); a **patch** bump changes only constraints or documentation.
- A new data release can keep the same schema version.

To report a data error, open an issue with the **Data error** form at <https://github.com/AleFire99/BS_Database/issues/new/choose>.
