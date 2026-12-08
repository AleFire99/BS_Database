# Site design

The visual design of the site ([review-browser.md](../architecture/review-browser.md)). The look follows the BSS_app mobile app (visual reference: BSS_app, read only; nothing is copied from its code and it is never changed): dark by default, a near-black surface stack, amber accent, round colour dots and compact rows. The layout of the review browser comes from the original review-tool canvas, then called Corecheck, ([claude.ai artifact](https://claude.ai/code/artifact/86c2e839-229f-4997-8b88-62aeaf302d41)); this page keeps the tokens and components in the repository (the file keeps its old name, `corecheck.md`). The CSS is `web/css/app.css`, where the tokens are custom properties. The sample data in the canvas is invented; the page shows only real data.

## Fonts

| Use | Font | Fallback |
| --- | --- | --- |
| UI | Inter 400, 500, 600 | `Noto Sans JP`, `system-ui`, `Segoe UI`, `sans-serif` |
| Numbers, card numbers, field paths | JetBrains Mono 400, 500 | `ui-monospace`, `Menlo`, `Consolas`, `monospace` |
| Japanese original text (card detail, #186) | Noto Sans JP 400, 500 | system |

The fonts load from the Google Fonts `css2` link with `display=swap`; the system fallback applies until then or when it is blocked. Base size 13px, line height 1.45; the mobile layout uses 14px for the content that is read. Strong elements (brand, active segment, primary button) are bold, as in BSS_app.

## Colour tokens

The dark column is BSS_app's `theme.ts` (`bg`, `surface`, `border`, `text`, `textMuted`, `accent`). The light theme keeps the same roles on a neutral grey scale with the amber darkened to `#8F5B00` so that links and the primary button stay readable.

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--bg` | `#F5F5F5` | `#121212` | Page |
| `--surface` | `#FFFFFF` | `#1E1E1E` | Header, cards, table |
| `--sunken` | `#EEEEEE` | `#2A2A2A` | Chips, hover, track |
| `--line` | `#E0E0E0` | `#333333` | Dividers |
| `--line2` | `#C4C4C4` | `#4A4A4A` | Control borders |
| `--fg` | `#212121` | `#F5F5F5` | Text |
| `--muted` | `#616161` | `#9E9E9E` | Secondary text |
| `--accent` | `#8F5B00` | `#F9A825` | Links, focus, selection, brand, active segment |
| `--on-accent` | `#FFFFFF` | `#121212` | Text on an accent fill (primary button, active segment) |
| `--accent-soft` | `#FDF0D0` | `#3B2F0F` | Selected filter |
| `--sel` | `#FFF6E0` | `#2A2412` | Selected row and tile |
| `--err-fg` / `--err-bg` | `#B42318` / `#FDEDEB` | `#FF8A80` / `#3D1F1F` | Error severity |
| `--warn-fg` / `--warn-bg` | `#8A5100` / `#FDF3DF` | `#FFCC80` / `#3A2C14` | Warning severity |
| `--info-fg` / `--info-bg` | `#1565C0` / `#E3F0FC` | `#90CAF9` / `#1D2B3A` | Info severity |
| `--ok-fg` / `--ok-bg` | `#27682B` / `#E6F2E6` | `#81C784` / `#1F3322` | Reviewed badge |

The theme is dark unless the visitor chose light: `theme-init.js` reads `localStorage` (`corecheck.theme`, an old key name kept so earlier choices survive; value `light`) before first paint and does not follow `prefers-color-scheme`. The toggle (`t`) stores `light` or `dark`.

### Contrast (WCAG, text pairs, computed from the hex values)

| Pair | Light | Dark |
| --- | --- | --- |
| `--fg` on `--bg` / `--surface` | 14.77 / 16.10 | 17.18 / 15.29 |
| `--muted` on `--bg` / `--surface` / `--sunken` | 5.68 / 6.19 / 5.34 | 6.99 / 6.22 / 5.36 |
| `--accent` on `--bg` / `--surface` / `--accent-soft` | 5.26 / 5.73 / 5.06 | 9.51 / 8.46 / 6.66 |
| `--on-accent` on `--accent` | 5.73 | 9.51 |
| `--fg` on `--sel` | 14.96 | 14.17 |
| error / warning / info / ok text on its tint | 5.79 / 5.85 / 4.96 / 5.87 | 6.50 / 9.16 / 8.23 / 6.71 |
| rarity X / R / U / C / M / P on `--surface` | 5.50 / 5.62 / 5.75 / 10.05 / 8.20 / 5.32 | 7.90 / 6.13 / 7.53 / 8.87 / 6.98 / 6.83 |

All text pairs are at least 4.5:1.

### Card colours and rarity

Card colours (dots) are BSS_app's `COLOR_MAP` in both themes: red `#E53935`, purple `#8E24AA`, green `#43A047`, white `#EEEEEE`, yellow `#FDD835`, blue `#1E88E5`, each with a 1px inset ring `rgba(110,110,110,.45)` so the white and yellow dots stay visible on a light surface. The colour filter buttons are 26px round dots at 70% opacity; pressed they are fully opaque with a 2px ring in the text colour (BSS_app's gem row). Tile placeholders use a tint per colour (`--tint-*`): the colour mixed 16% into the surface (dark `#1E1E1E`, light `#FFFFFF`), for example red `#3E2222` dark and `#FBDFDF` light.

Rarity is a small outlined pill (`.rar`, `rarityBadge()` in `web/js/dom.js`) coloured by family. BSS_app defines X `#FF6F00`, R `#C62828`, UC `#1565C0` and C `#424242`; as text on a surface those do not all reach 4.5:1 (white on `#FF6F00` is 2.8:1), so each family has a text token per theme (`--rar-*`, hue kept, lightness shifted):

| Family | Codes | Light | Dark |
| --- | --- | --- | --- |
| X | X, AX, NX, GX, CX, TX, PX, PXV, X10TH, XHOLO, XM, XPARA, XPARA_FW | `#B34700` | `#FF9A40` |
| R | R, TR | `#C62828` | `#EF7A78` |
| U (BSS_app UC) | U | `#1565C0` | `#64B5F6` |
| C | C | `#424242` | `#BDBDBD` |
| M (own) | M, LM, EX, SAGA, SJ, KA, KF | `#7B1FA2` | `#CE93D8` |
| Promo (own) | P, CP, PB, PCR | `#00796B` | `#4DB6AC` |

Any other code, or a missing rarity, shows muted text or a dash.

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

- **Header**: logo, "BS Database", the data-version and build-date chip in mono, theme button, shortcuts button. A slot (`#header-extra`) is for the report button (#186).
- **Search**: one field with the `/` key hint, placeholder "Search name, card number or effect text".
- **Filter bar**: six colour toggle buttons (26px, ring and soft fill when on), selects for cost, type, set and family, then a "Review" group of four dashed pill toggles (solid when on): Has findings, Machine-translated, Missing image, Missing English.
- **Active chips**: one chip per filter with a remove button, and "Clear all".
- **Toolbar**: "N cards of M" (live region), sort select and direction button, thumbnails toggle (grid only), Table and Grid segmented control.
- **Table**: columns Number (mono, `+n` for more numbers), Name, Colour, Type, Cost, Set, English name badges, Findings. Selected row: `--sel` fill and a 3px accent bar. Missing English name: italic muted "No English name".
- **Grid**: 5:7 placeholder tile tinted by the first colour, number, findings, name (two lines), badges. With thumbnails on, the image replaces the placeholder.
- **Mobile (below 720px)**: stacked header, filters in a bottom sheet behind a "Filters · n" pill, list rows of three lines (number, colours, findings; name; type, cost and set, badges).
- **Dialog**: the shortcuts help, and the report dialog (field select, current value, what is wrong, expected value, finding, include-link checkbox, title preview, Cancel and "Continue to GitHub").
- **Card detail** (#186): a 720px right panel over the list from 1100px up, full screen below. A sticky bar (Close or Results, "Show original" switch), title block (numbers, type, colours, English name with badges, Japanese name when shown), actions (Open the batspi page, Report a problem), findings panel (grouped by severity, "No findings" state in the ok tint), then image column and groups: gameplay, effects, families, flavor text, identity and printings, provenance. The canvas says "official page"; the page links batspi only.

- **Deck components** (#251): the header gets a "Decks" button and an active-deck select with an "Open" button. The `+` add button (28px, accent outline, filled on hover or focus) is the last column of a table row (a 44px column at the right on mobile), the top-right corner of a tile, and "+ Add to deck" on the card detail. A toast (bottom centre, surface with `--line2` border) confirms an add. **Deck list**: a grid of cards like BSS_app's DeckItem (surface, 10px radius, accent border when active): name, "Active" tag, count in accent, then format chip, colour dot counts, average cost and type counts, date, and small action buttons (Delete in the error tint). **Deck editor**: a 22px editable name, a Standard/Eternal segmented control, the total, then one table per card type (rows: mono number, name, cost, colour dot, legality badges, − count + and ×); unknown numbers sit in a warning-tinted group; the legality panel is a 320px sticky column (above the list below 900px).

### Badges

| Badge | Look | Code |
| --- | --- | --- |
| Reviewed | green text on `--ok-bg` | `translation_statuses.code = reviewed` |
| Machine | muted text, solid border | `machine` |
| Pending | warning text, dashed border | `pending` |
| Failed | error text, dashed border | `failed` |
| Source | mono 10px, neutral border | `translation_sources.code`: batspi, official, fandom, manual, machine |

The table badges describe the English name. The canvas draws "Glossary", "MT" and "Missing"; the page uses the real status and source codes instead.

### Legality badges

Always text, never colour alone; same size as the status badges (11px, 4px radius).

| Badge | Look | Meaning |
| --- | --- | --- |
| Standard | `--ok-fg` on `--ok-bg` | Standard-legal |
| Eternal | `--info-fg` on `--info-bg` | Eternal-legal |
| Banned | bold `--err-fg` on `--err-bg`, error border; shown alone | not playable |
| Limited n | `--warn-fg` on `--warn-bg`, dashed border | at most n copies |
| Unlimited | same as Limited | any number of copies |

### Findings indicator

A dot and "Err n", "Warn n" or "Info n": the worst severity of the card and its total count. No findings: a muted dash.

### States

- **Loading**: a card with a progress bar, "4.2 of 11.8 MB" and a percentage; then "Preparing search".
- **Error**: the same card with a red border, a title and a reason, a Retry button when a retry can help, and technical detail in mono. Cases: schema mismatch, fetch failure or HTTP error, unsupported browser (no WebAssembly or `DecompressionStream`), damaged file.
- **Empty results**: "No cards match", the count each active filter would give if removed, "Remove \<filter\>" buttons, "Clear search" and "Clear all filters".

### Shortcuts

`/` search, `j` and `k` move, `Enter` open, `g` table or grid, `t` theme, `Esc` close or clear, `?` help.
