# 0015. Image links checked by sample, no local images

- Status: Proposed
- Date: 2026-12-07

## Context

[ADR 0006](0006-scraping-and-redistribution-policy.md) forbids redistributing the site's images, and [ADR 0013](0013-static-review-browser.md) lets the review browser hotlink them. Epic [#13](https://github.com/AleFire99/BS_Database/issues/13) (images) first meant to download every image into a local mirror. At Gate A (revision 2) the owner dropped that, because of the space it takes and the crawl time: the database holds 41,234 image rows, of which 20,617 are large images, and at the 10 s `Crawl-delay` of batspi.com (policy R5, #207) the large ones alone take about 57 hours.

The image URLs are copied from the gallery markup of the card pages, not derived by our code, so the risk is not a wrong rule but a dead link. We still want evidence that the links work before v1.0.0.

## Decision drivers

- No image is stored or redistributed (ADR 0006).
- A bounded crawl, polite to the site (policy R1 to R8).
- Evidence about link health that can be repeated and compared.

## Options considered

1. **Local mirror**: download every image. It gives offline images and hashes, but needs the space, hours of crawling and a redistribution decision that ADR 0006 already answered.
2. **Full link check**: a HEAD request for every URL. It stores nothing, but 20,617 large URLs take about 57 hours at 10 s.
3. **Sampled link check**: a HEAD request for a stratified sample (300 URLs by default, at least 5 per `card/<dir>`), about 50 minutes.

## Decision

Option 3. `bsdb images check` sends HEAD requests (a ranged `GET` of one byte if the server refuses HEAD with 405 or 501) through the same `HttpClient` gate, pacing, budget and stop rules as the scraper, and writes `data/images/check.json` (git-ignored). The database keeps `printing_images.source_url` only. A link counts as `ok` when the answer is 2xx and the content type is `image/*`. See [images](../architecture/images.md).

## Consequences

### Positive

- No image bytes are stored; the crawl is short and uses the existing policy gate.
- The sample is deterministic for a seed and every `<dir>` is covered, so a dir-specific problem shows.

### Negative and costs

- A sample proves little about the rare dead link; a full check stays possible with a large `--sample` (hours).
- The columns `path`, `sha256`, `width`, `height` and `mime_type` of `printing_images` have no use any more and are dropped in [#209](https://github.com/AleFire99/BS_Database/issues/209), a schema change handled there.
- Consumers hotlink the site; if it removes images, the links die and there is no local copy.
