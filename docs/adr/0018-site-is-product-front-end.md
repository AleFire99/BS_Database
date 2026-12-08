# 0018. The site is the product front end

- Status: Accepted (owner, 2026-12-08)
- Date: 2026-12-08

## Context

[ADR 0013](0013-static-review-browser.md) introduced a static page (`web/`, sql.js, GitHub Pages) as a throw-away review browser: not the product, no feature beyond review, to be removed once the Android app covered the review use (decision 9). After v1.0.0 the page was removed in [#227](https://github.com/AleFire99/BS_Database/issues/227).

On 2026-12-08 the owner reversed this: "it will be part of the final product". The next goal is deckbuilding on top of the released database and the rules of epic #229 ([ADR 0017](0017-deck-regulation-and-format-legality.md)). A static site can serve that with no backend, and it already exists in git history.

## Decision drivers

- One front end that every player can open without installing anything.
- No server to run, secure or pay for.
- The released, checksum-verified database stays the single source of truth ([ADR 0016](0016-release-versioning-and-licensing.md)).
- The attribution, fan-project notice and takedown route of [ADR 0006](0006-scraping-and-redistribution-policy.md) must stay on every view.

## Options considered

1. Static site in `web/` (plain HTML/CSS/ES modules, vendored sql.js, GitHub Pages), loading the released database. Free, no backend, already built and tested; a 40 MB database download on first visit.
2. Native app first. Better offline and performance, but a much larger build and no web link to share; postponed.
3. Backend with an API. Smaller transfers, but a server to host, secure and keep in sync with releases; not needed at this size.

## Decision

Option 1. `web/` (static, sql.js, no backend, GitHub Pages) is the product front end and stays public.

- It loads the released database: the deploy job downloads `battle_spirits.db` and `SHA256SUMS` from the release named in `DB_RELEASE`, verifies the checksum and the schema series (`EXPECTED_SCHEMA`, currently 1.1.x), then gzips it into the site. CI still builds no full database; the smoke test uses the fixture database built from the goldens.
- It will get the look of the BSS_app ([BSS_app](https://github.com/AleFire99/BSS_app)) for visual similarity only; BSS_app is never modified.
- It will get the deckbuilder of epic [#246](https://github.com/AleFire99/BS_Database/issues/246), built on `deck_rules`, `card_regulations` and `card_format_legality`.
- The rules about images, attribution, `noindex` and takedown of ADR 0013 (decisions 6 and 8) remain. ADR 0013 decision 9 (throw-away scope) no longer applies.

## Consequences

- Positive: players get browsing and deckbuilding in a browser; the database release is also the site's content, so one process publishes both.
- Negative: the site must follow every schema minor series (bump `EXPECTED_SCHEMA` and `DB_RELEASE`); the first load downloads the whole database; the site and its design now need maintenance as a product.
- ADR 0013 is superseded by this ADR (owner decision, 2026-12-08); its design decisions other than 9 still describe the page.

## Links

- Issues: [#246](https://github.com/AleFire99/BS_Database/issues/246), [#247](https://github.com/AleFire99/BS_Database/issues/247)
- Supersedes: [ADR 0013](0013-static-review-browser.md)
