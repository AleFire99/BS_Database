# Corecheck design

The visual design of the review browser ([review-browser.md](../architecture/review-browser.md)). The source is the Corecheck canvas ([claude.ai artifact](https://claude.ai/code/artifact/86c2e839-229f-4997-8b88-62aeaf302d41)); this page keeps the tokens and components in the repository. The CSS is `web/css/app.css`, where the tokens are custom properties. The sample data in the canvas is invented; the page shows only real data.

## Fonts

| Use | Font | Fallback |
| --- | --- | --- |
| UI | Inter 400, 500, 600 | `Noto Sans JP`, `system-ui`, `Segoe UI`, `sans-serif` |
| Numbers, card numbers, field paths | JetBrains Mono 400, 500 | `ui-monospace`, `Menlo`, `Consolas`, `monospace` |
| Japanese original text (card detail, #186) | Noto Sans JP 400, 500 | system |

The fonts load from the Google Fonts `css2` link with `display=swap`; the system fallback applies until then or when it is blocked. Base size 13px, line height 1.45; the mobile layout uses 14px for the content that is read.

## Colour tokens

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--bg` | `#F7F7F5` | `#131416` | Page |
| `--surface` | `#FFFFFF` | `#1A1B1E` | Header, cards, table |
| `--sunken` | `#F1F1EE` | `#222327` | Chips, hover, track |
| `--line` | `#E6E5E1` | `#2C2E33` | Dividers |
| `--line2` | `#D3D2CD` | `#3C3E45` | Control borders |
| `--fg` | `#1C1C1A` | `#E9E9EA` | Text |
| `--muted` | `#62615C` | `#A3A4A9` | Secondary text |
| `--accent` | `#2F4FC4` | `#93A8FF` | Links, focus, selection |
| `--accent-soft` | `#EDF0FC` | `#232A4A` | Selected filter |
| `--sel` | `#EEF1FC` | `#1F2645` | Selected row |
| `--err-fg` / `--err-bg` | `#B42318` / `#FDEDEB` | `#FF9B8F` / `#3A1F1D` | Error severity |
| `--warn-fg` / `--warn-bg` | `#8A5100` / `#FDF3DF` | `#F2C26B` / `#382C16` | Warning severity, review tool tag |
| `--info-fg` / `--info-bg` | `#2F4FC4` / `#ECEFFB` | `#A9B8FF` / `#232946` | Info severity |
| `--ok-fg` / `--ok-bg` | `#1F6645` / `#E5F2EA` | `#86D3A8` / `#1D3328` | Reviewed badge |

Text pairs meet 4.5:1 in both themes. The theme follows `prefers-color-scheme`; the toggle (`t`) stores `light` or `dark` in `localStorage` (`corecheck.theme`).

Card colours (dots): red `#D9574A`, purple `#9068D0`, green `#3E9E67`, white `#ECE9E4`, yellow `#D8A831`, blue `#3D82D6`, each with a 1px inset ring `rgba(110,110,110,.45)`. Tile placeholders use a tint per colour (`--tint-*`, for example red `#F6E2DF` light and `#372422` dark).

## Spacing and radii

| Token | Value |
| --- | --- |
| Spacing | 4, 8, 12, 16, 24 px (`--s1` to `--s5`) |
| Radius | 4 (badges, keys), 6 (buttons, selects), 8 (search, results), 10 (dialogs, cards), full for pills |
| Header | min height 52px |
| Search box | 44px high |
| Controls | 30px selects and pills, 32px buttons; 40px touch targets in the mobile sheet |
| Table row | 40px (72px on mobile) |
| Page width | max 1560px |

## Components

- **Header**: logo, "Corecheck", a "review tool" tag, the data-version and build-date chip in mono, theme button, shortcuts button. A slot (`#header-extra`) is for the report button (#186).
- **Search**: one field with the `/` key hint, placeholder "Search name, card number or effect text".
- **Filter bar**: six colour toggle buttons (26px, ring and soft fill when on), selects for cost, type, set and family, then a "Review" group of four dashed pill toggles (solid when on): Has findings, Machine-translated, Missing image, Missing English.
- **Active chips**: one chip per filter with a remove button, and "Clear all".
- **Toolbar**: "N cards of M" (live region), sort select and direction button, thumbnails toggle (grid only), Table and Grid segmented control.
- **Table**: columns Number (mono, `+n` for more numbers), Name, Colour, Type, Cost, Set, English name badges, Findings. Selected row: `--sel` fill and a 3px accent bar. Missing English name: italic muted "No English name".
- **Grid**: 5:7 placeholder tile tinted by the first colour, number, findings, name (two lines), badges. With thumbnails on, the image replaces the placeholder.
- **Mobile (below 720px)**: stacked header, filters in a bottom sheet behind a "Filters · n" pill, list rows of three lines (number, colours, findings; name; type, cost and set, badges).
- **Dialog**: the shortcuts help, and the report dialog (field select, current value, what is wrong, expected value, finding, include-link checkbox, title preview, Cancel and "Continue to GitHub").
- **Card detail** (#186): a 720px right panel over the list from 1100px up, full screen below. A sticky bar (Close or Results, "Show original" switch), title block (numbers, type, colours, English name with badges, Japanese name when shown), actions (Open the batspi page, Report a problem), findings panel (grouped by severity, "No findings" state in the ok tint), then image column and groups: gameplay, effects, families, flavor text, identity and printings, provenance. The canvas says "official page"; the page links batspi only.

### Badges

| Badge | Look | Code |
| --- | --- | --- |
| Reviewed | green text on `--ok-bg` | `translation_statuses.code = reviewed` |
| Machine | muted text, solid border | `machine` |
| Pending | warning text, dashed border | `pending` |
| Failed | error text, dashed border | `failed` |
| Source | mono 10px, neutral border | `translation_sources.code`: batspi, official, fandom, manual, machine |

The table badges describe the English name. The canvas draws "Glossary", "MT" and "Missing"; the page uses the real status and source codes instead.

### Findings indicator

A dot and "Err n", "Warn n" or "Info n": the worst severity of the card and its total count. No findings: a muted dash.

### States

- **Loading**: a card with a progress bar, "4.2 of 11.8 MB" and a percentage; then "Preparing search".
- **Error**: the same card with a red border, a title and a reason, a Retry button when a retry can help, and technical detail in mono. Cases: schema mismatch, fetch failure or HTTP error, unsupported browser (no WebAssembly or `DecompressionStream`), damaged file.
- **Empty results**: "No cards match", the count each active filter would give if removed, "Remove \<filter\>" buttons, "Clear search" and "Clear all filters".

### Shortcuts

`/` search, `j` and `k` move, `Enter` open, `g` table or grid, `t` theme, `Esc` close or clear, `?` help.
