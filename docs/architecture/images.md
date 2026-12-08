# Image link check

Epic [#13](https://github.com/AleFire99/BS_Database/issues/13), decision in [ADR 0015](../adr/0015-image-links-checked-by-sample-no-local-images.md): no image is downloaded or stored. The database keeps `printing_images.source_url` only, copied from the gallery markup of the card pages ([batspi, section 7](../sources/batspi.md#7-images)). `bsdb images check` samples those URLs and sends HEAD requests to see whether they still resolve to an image.

## Command

```bash
uv run bsdb images check --dry-run     # sample size per dir and time estimate, no request
uv run bsdb images check               # 300 large URLs, writes data/images/check.json
```

Options: `--db PATH` (default `data/battle_spirits.db`), `--sample N` (300), `--size large|small|all` (`large`), `--prefix DIR` (one `card/<dir>`), `--seed N` (0), `--out PATH` (`data/images/check.json`, git-ignored), `--dry-run`. At the end it prints a table per dir. The run goes through the polite `HttpClient` (robots.txt, `Crawl-delay`, request budget, backoff), so 300 URLs take about 50 minutes at 10 s. A 403 or an exhausted budget stops the run: the partial report is still written, with a `stopped` field, and the exit code is 1.

```mermaid
flowchart LR
    DB["printing_images (built DB)"] --> S["sample_urls (stratified by dir)"]
    S --> C["HttpClient.check"]
    C -->|"HEAD"| H["batspi.com"]
    C -->|"405 or 501: ranged GET"| H
    C --> R["check.json"]
```

## Sampling

URLs are grouped by the `card/<dir>/` path segment (17 dirs: `BSC`, `BS0` to `BS7`, `CB0` to `CB3`, `CBX`, `SD`, `ETC`, `26R`). Every dir gets at least `min(5, available)` URLs, the rest of `--sample` is shared in proportion to the dir sizes. The choice is deterministic for a seed and the output is sorted by URL. A very small `--sample` can therefore return more than `N` URLs.

## Outcomes

| Outcome | Rule |
| --- | --- |
| `ok` | status 2xx (including 206) and content type `image/*` |
| `not_found` | 404 or 410 |
| `not_image` | status 2xx but another content type, for example `text/html` |
| `error` | any other status (including a redirect, which is never followed, so the request cannot leave the policy gate), a transport failure after the retries, or a URL the policy gate refuses |

## JSON format

```json
{
  "checked_at": "2026-12-07T10:00:00+00:00",
  "db": "data/battle_spirits.db",
  "size": "large",
  "sample": 300,
  "delay_s": 10.0,
  "results": [
    {"url": "https://batspi.com/card/BS7/BS72-007.jpg", "dir": "BS7", "size": "large",
     "status": 200, "content_type": "image/jpeg", "content_length": 51234, "outcome": "ok"}
  ],
  "summary": {"BS7": {"checked": 20, "ok": 20, "not_found": 0, "not_image": 0, "error": 0}},
  "stopped": "Blocked: 403: ..."
}
```

`stopped` exists only when the run ended early. The file is written atomically (temporary file, then rename).

## Build integration

[#209](https://github.com/AleFire99/BS_Database/issues/209). `printing_images` keeps only `id`, `printing_id`, `image_size_id`, `position` and `source_url`: the columns `path`, `sha256`, `width`, `height` and `mime_type` were always NULL and are dropped.

`bsdb build --image-check PATH` (default `<BSDB_IMAGES_DIR>/check.json` when that file exists) loads the `results` of a check report into a temporary table (`temp.image_check`, not in `schema.sql`, never in the shipped database). Rule Q043 (warning) then lists every `printing_images` row whose `source_url` has the outcome `not_found` or `not_image`, with entity kind `printing_image`. Without a report the table is empty and the rule has no rows. The build report records the file used (`image_check`: path, `checked_at`, number of results). Only the checked sample can be flagged: URLs not in the report are not judged.

## Pilot results

The first live run ([#209](https://github.com/AleFire99/BS_Database/issues/209), 2026-12-07, finished 09:36 UTC) checked the default sample: 300 `large` URLs from the full local build (41,234 image rows), at least 5 from each of the 17 folders.

| Folder | Checked | ok | Folder | Checked | ok |
| --- | ---: | ---: | --- | ---: | ---: |
| `26R` | 6 | 6 | `BSC` | 35 | 35 |
| `BS0` | 20 | 20 | `CB0` | 14 | 14 |
| `BS1` | 22 | 22 | `CB1` | 14 | 14 |
| `BS2` | 18 | 18 | `CB2` | 13 | 13 |
| `BS3` | 21 | 21 | `CB3` | 10 | 10 |
| `BS4` | 23 | 23 | `CBX` | 5 | 5 |
| `BS5` | 23 | 23 | `ETC` | 21 | 21 |
| `BS6` | 20 | 20 | `SD` | 20 | 20 |
| `BS7` | 15 | 15 | | | |

- **Every URL is `ok`**: status 200, `image/jpeg`. No `not_found`, `not_image` or `error` outcome, so no folder needs a fix. The URLs come from batspi's own gallery markup, not from a rule of ours, which explains the clean result. The `<dir>` prefixes that `batspi.md` §7 lists as untested (`LM`, `PB`, `PX` and others) do not occur as folders: their images sit under the 17 folders above.
- **Pacing**: the client read `Crawl-delay: 10` and the run took about 52 min. batspi closed the connection 3 times (`RemoteDisconnected`), and each request succeeded on its first retry after 5 s. No 403 and no challenge page.
- **Size**: a `large` image is 38–142 KB (mean 84 KB, from `Content-Length`). A local mirror of the 20,617 `large` images would take about 1.7 GB and about 57 h at 10 s, which supports [ADR 0015](../adr/0015-image-links-checked-by-sample-no-local-images.md).
- **Build**: the full build with this report gives Q043 = 0.
