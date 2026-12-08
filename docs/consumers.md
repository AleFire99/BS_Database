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
sqlite3 battle_spirits.db 'PRAGMA user_version'        # 10000 = schema 1.0.0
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
- `card_faces`: links the two numbers of a flip card ([ADR 0014](adr/0014-flip-card-faces-linked-per-number.md)).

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

## 5. Images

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

## 6. Attribution: what you must keep

No licence is granted for the card data. The card names, texts and values belong to BANDAI / SUNRISE and their respective holders. The code is GPL-3.0-or-later. If you show or redistribute the data, keep the texts of the `notices` table with it: the batspi attribution and fan-project notice, the credit for the quickmt-ja-en translation model (CC-BY-4.0), and the takedown route.

```sql
SELECT kind, text FROM notices ORDER BY id;
```

The policy is in [sources/policy.md §4](sources/policy.md#4-redistribution-and-attribution).

## 7. Upgrading

- There are no migrations ([ADR 0011](adr/0011-schema-sql-source-of-truth-without-migrations.md)). To upgrade, download the new release and replace the file.
- Do not keep your own data in this file. Store it in a separate database and attach it with `ATTACH DATABASE`, keyed by `card_numbers.number`. Row ids may change between releases; card numbers do not.
- A **major** schema bump (2.0.0) means a breaking rename or removal. Read the release's CHANGELOG section before you upgrade.
- A **minor** bump adds tables or columns; a **patch** bump changes only constraints or documentation.
- A new data release can keep the same schema version.

To report a data error, open an issue with the **Data error** form at <https://github.com/AleFire99/BS_Database/issues/new/choose>.
