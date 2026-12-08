// The browse view: search, filters, table and image grid over the catalog.
import { addButton, addToActive } from "./deckapp.js";
import { clear, fmt, h, legalityBadges } from "./dom.js";
import {
  COST_MAX_EXACT,
  FORMAT_FILTERS,
  REVIEW_FLAGS,
  SORTS,
  activeFilters,
  applyFilters,
  clearFilters,
  parseState,
  serializeState,
  withoutFilter,
} from "./filters.js";
import { SEVERITY_NAME } from "./data.js";
import { imagesAllowed, setThumbnails, smallImageUrl, thumbnailsOn } from "./images.js";
import { register } from "./router.js";
import { search } from "./search.js";
import { VirtualList } from "./virtual.js";

const $id = (id) => document.getElementById(id);
const mobileQuery = matchMedia("(max-width: 720px)");

const ROW_HEIGHT = 40;
const ROW_HEIGHT_MOBILE = 72;
const TILE_MIN_WIDTH = 176;

let ctx = null;
let state = parseState(new URLSearchParams());
let results = [];
let searchIds = null;
let searchedQ = null;
let selId = null;
let list = null;
let thumbs = false;
let ready = false;
let lastSearchMs = 0;

export const stats = { get lastSearchMs() { return lastSearchMs; } };

// ---------------------------------------------------------------- building

function option(value, label) {
  return h("option", { value }, label);
}

function buildControls(catalog) {
  const colorBox = $id("f-colors");
  colorBox.append(h("span", { class: "muted label" }, "Colour"));
  for (const c of catalog.colors) {
    colorBox.append(
      h(
        "button",
        { type: "button", class: "color-btn", dataset: { color: c.code }, "aria-label": c.name, "aria-pressed": "false", title: c.name },
        h("span", { class: `dot c-${c.code}` }),
      ),
    );
  }
  $id("f-cost").append(option("", "Any"), ...Array.from({ length: COST_MAX_EXACT + 1 }, (_, i) => option(String(i), String(i))), option(`${COST_MAX_EXACT + 1}+`, `${COST_MAX_EXACT + 1}+`));
  $id("f-type").append(option("", "Any"), ...catalog.types.map((t) => option(t.code, t.name)));
  $id("f-set").append(option("", "Any"), ...catalog.products.map((p) => option(String(p.id), p.code ? `${p.code} · ${p.name}` : p.name)));
  $id("f-set").closest("label").after(h("a", { id: "f-set-open", class: "set-open", href: "#/", hidden: true }, "Open set view →"));
  $id("f-family").append(option("", "Any"), ...catalog.families.map((f) => option(String(f.id), f.name)));
  $id("f-format").append(option("", "All"), ...FORMAT_FILTERS.map((f) => option(f.key, f.label)));
  const review = $id("f-review");
  review.append(h("span", { class: "muted label" }, "Review"));
  for (const f of REVIEW_FLAGS) {
    review.append(h("button", { type: "button", class: "flag-btn", dataset: { flag: f.key }, "aria-pressed": "false" }, f.label));
  }
  $id("sort").append(...SORTS.map((s) => option(s.key, s.label)));
}

const COLUMNS = [
  { sort: "number", label: "Number", cls: "c-num" },
  { sort: "name", label: "Name", cls: "c-name" },
  { sort: null, label: "Colour", cls: "c-colors" },
  { sort: "type", label: "Type", cls: "c-type" },
  { sort: "cost", label: "Cost", cls: "c-cost" },
  { sort: "set", label: "Set", cls: "c-set" },
  { sort: null, label: "Legality", cls: "c-leg" },
  { sort: null, label: "English name", cls: "c-trans" },
  { sort: "findings", label: "Findings", cls: "c-find" },
  { sort: null, label: "Deck", cls: "c-add" },
];

function buildHead() {
  const head = $id("thead");
  for (const col of COLUMNS) {
    const cell = h("div", { class: `cell ${col.cls}`, role: "columnheader", dataset: col.sort ? { sort: col.sort } : {} });
    if (col.sort) cell.append(h("button", { type: "button", class: "th-btn", dataset: { sort: col.sort } }, col.label, h("span", { class: "arrow", "aria-hidden": "true" })));
    else cell.append(col.label);
    head.append(cell);
  }
}

// ---------------------------------------------------------------- rendering

function colorDots(card) {
  return h(
    "span",
    { class: "dots", title: card.colors.join(" / ") || "no colour" },
    card.colors.length ? card.colors.map((c) => h("span", { class: `dot c-${c}` })) : h("span", { class: "muted" }, "–"),
    h("span", { class: "sr-only" }, card.colors.join(", ")),
  );
}

function findingIndicator(card) {
  if (!card.findN) return h("span", { class: "find none" }, "–", h("span", { class: "sr-only" }, "no findings"));
  const sev = SEVERITY_NAME[card.findTop];
  const word = { error: "Err", warning: "Warn", info: "Info" }[sev];
  return h("span", { class: `find sev-${sev}`, title: `${card.findN} findings, worst: ${sev}` }, h("span", { class: "sev-dot" }), `${word} ${card.findN}`);
}

function transBadges(card) {
  return h(
    "span",
    { class: "badges" },
    h("span", { class: `badge st-${card.status}`, title: `English name status: ${card.status}` }, card.status),
    card.source ? h("span", { class: "badge src", title: `English name source: ${card.source}` }, card.source) : null,
  );
}

function nameText(card) {
  return card.nameEn || "No English name";
}

function renderRow(index) {
  const card = results[index];
  const meta = `${card.typeName} · cost ${card.cost}${card.setLabel ? ` · ${card.setLabel}` : ""}`;
  const row = h(
    "div",
    { class: `row${card.id === selId ? " is-selected" : ""}`, role: "row", "aria-selected": card.id === selId ? "true" : "false", dataset: { id: card.id } },
    h("span", { class: "cell c-num mono", role: "cell" }, card.num, card.numCount > 1 ? h("span", { class: "more", title: `${card.numCount} card numbers` }, ` +${card.numCount - 1}`) : null),
    h("span", { class: "cell c-name", role: "cell" }, h("a", { href: `#/card/${card.id}`, class: card.nameEn ? "" : "missing" }, nameText(card))),
    h("span", { class: "cell c-colors", role: "cell" }, colorDots(card)),
    h("span", { class: "cell c-type", role: "cell" }, card.typeName),
    h("span", { class: "cell c-cost num", role: "cell" }, String(card.cost)),
    h("span", { class: "cell c-set", role: "cell" }, card.setId == null ? "–" : h("a", { href: `#/set/${card.setId}`, class: "set-link", title: `Open the set view: ${card.setLabel}` }, card.setLabel)),
    h("span", { class: "cell c-meta muted", role: "cell" }, meta),
    h("span", { class: "cell c-leg", role: "cell" }, legalityBadges(card)),
    h("span", { class: "cell c-trans", role: "cell" }, transBadges(card)),
    h("span", { class: "cell c-find", role: "cell" }, findingIndicator(card)),
    h("span", { class: "cell c-add", role: "cell" }, addButton(card)),
  );
  return row;
}

function placeholderBox(card, text) {
  return h(
    "span",
    { class: `ph tint-${card.colors[0] || "none"}` },
    h("span", { class: "ph-icon", "aria-hidden": "true" }),
    h("span", { class: "muted" }, text),
    h("span", { class: "ph-meta" }, `${card.typeName} · cost ${card.cost}`),
  );
}

function renderTile(index) {
  const card = results[index];
  let media;
  const url = thumbs ? smallImageUrl(ctx.db, card.id) : null;
  if (url) {
    const img = h("img", { src: url, alt: "", referrerpolicy: "no-referrer", loading: "lazy", decoding: "async", class: "thumb" });
    img.addEventListener("error", () => img.replaceWith(placeholderBox(card, "Image failed to load")));
    media = img;
  } else if (thumbs) {
    media = placeholderBox(card, "No image");
  } else {
    media = placeholderBox(card, "Thumbnails off");
  }
  return h(
    "div",
    { class: "tile", dataset: { id: card.id } },
    h(
      "a",
      { class: `tile-card${card.id === selId ? " is-selected" : ""}`, href: `#/card/${card.id}` },
      media,
      h("span", { class: "tile-line" }, h("span", { class: "mono muted" }, card.num), findingIndicator(card)),
      h("span", { class: "tile-name" }, h("span", { class: card.nameEn ? "" : "missing" }, nameText(card)), transBadges(card)),
      h("span", { class: "tile-leg" }, legalityBadges(card)),
    ),
    addButton(card),
  );
}

function layout() {
  if (state.view === "grid") {
    const width = list.scroller.clientWidth || 800;
    const columns = Math.max(2, Math.floor(width / TILE_MIN_WIDTH));
    const tileW = width / columns;
    return { columns, itemHeight: Math.round((tileW - 18) * 1.4 + 130) };
  }
  return { columns: 1, itemHeight: mobileQuery.matches ? ROW_HEIGHT_MOBILE : ROW_HEIGHT };
}

function relayout() {
  const next = layout();
  if (next.columns !== list.columns || next.itemHeight !== list.itemHeight) list.setLayout({ count: results.length, ...next });
}

// ---------------------------------------------------------------- state

function filterLabel(f) {
  const { catalog } = ctx;
  switch (f.key) {
    case "color":
      return `Colour: ${catalog.colors.find((c) => c.code === f.value)?.name || f.value}`;
    case "cost":
      return `Cost: ${f.value}`;
    case "type":
      return `Type: ${catalog.types.find((t) => t.code === f.value)?.name || f.value}`;
    case "set": {
      const p = catalog.productsById.get(Number(f.value));
      return `Set: ${p ? p.label : f.value}`;
    }
    case "format":
      return `Format: ${FORMAT_FILTERS.find((x) => x.key === f.value)?.label || f.value}`;
    case "family":
      return `Family: ${catalog.families.find((x) => x.id === Number(f.value))?.name || f.value}`;
    default:
      return REVIEW_FLAGS.find((r) => r.key === f.value).label;
  }
}

function runSearch() {
  if (state.q !== searchedQ) {
    const t0 = performance.now();
    searchIds = search(ctx.db, state.q);
    lastSearchMs = performance.now() - t0;
    searchedQ = state.q;
  }
}

function refresh({ resetScroll = false } = {}) {
  runSearch();
  results = applyFilters(ctx.catalog, state, searchIds);
  if (selId !== null && !results.some((c) => c.id === selId)) selId = null;
  syncControls();
  const empty = results.length === 0;
  $id("scroller").hidden = empty;
  $id("thead").hidden = empty || state.view === "grid";
  $id("empty").hidden = !empty;
  if (empty) renderEmpty();
  const next = layout();
  list.setLayout({ count: results.length, ...next });
  if (resetScroll) list.scrollToTop();
  list.render();
}

function commit(patch, { push = true, resetScroll = true } = {}) {
  state = { ...state, ...patch };
  refresh({ resetScroll });
  writeHash(push);
}

function writeHash(push) {
  const hash = serializeState(state);
  if (location.hash === hash || (hash === "#/" && (location.hash === "" || location.hash === "#"))) return;
  if (push) location.hash = hash;
  else history.replaceState(null, "", hash);
}

function syncControls() {
  const search = $id("search");
  if (search.value !== state.q) search.value = state.q;
  for (const btn of document.querySelectorAll(".color-btn")) btn.setAttribute("aria-pressed", String(state.colors.includes(btn.dataset.color)));
  for (const btn of document.querySelectorAll(".flag-btn")) btn.setAttribute("aria-pressed", String(state.flags.includes(btn.dataset.flag)));
  for (const key of ["cost", "type", "set", "family", "format"]) $id(`f-${key}`).value = state[key];
  $id("sort").value = state.sort;
  const setOpen = $id("f-set-open");
  setOpen.hidden = !state.set;
  if (state.set) setOpen.href = `#/set/${state.set}`;
  const desc = state.dir === "desc";
  $id("dir").textContent = desc ? "↓ Descending" : "↑ Ascending";
  $id("dir").setAttribute("aria-label", `Sort direction: ${desc ? "descending" : "ascending"}. Click to reverse.`);
  $id("view-table").setAttribute("aria-pressed", String(state.view === "table"));
  $id("view-grid").setAttribute("aria-pressed", String(state.view === "grid"));
  $id("results").dataset.view = state.view;
  $id("images-opt").hidden = state.view !== "grid";
  for (const btn of document.querySelectorAll(".th-btn")) {
    const on = btn.dataset.sort === state.sort;
    btn.parentElement.setAttribute("aria-sort", on ? (desc ? "descending" : "ascending") : "none");
    btn.querySelector(".arrow").textContent = on ? (desc ? "↓" : "↑") : "";
  }

  const filters = activeFilters(state);
  const bar = $id("active");
  bar.hidden = filters.length === 0;
  clear(bar);
  if (filters.length) {
    bar.append(h("span", { class: "muted" }, "Active"));
    for (const f of filters) {
      const label = filterLabel(f);
      bar.append(
        h(
          "span",
          { class: "chip-filter" },
          f.key === "color" ? h("span", { class: `dot c-${f.value}` }) : null,
          label,
          h("button", { type: "button", class: "chip-x", "aria-label": `Remove filter ${label}`, onclick: () => commit(withoutFilter(state, f)) }, "×"),
        ),
      );
    }
    bar.append(h("button", { type: "button", class: "link-btn", onclick: () => commit(clearFilters(state)) }, "Clear all"));
  }
  $id("filters-open").textContent = filters.length ? `Filters · ${filters.length}` : "Filters";

  const n = results.length;
  const countEl = $id("count");
  clear(countEl).append(h("strong", {}, `${fmt.format(n)} ${n === 1 ? "card" : "cards"}`), " ", h("span", { class: "muted" }, `of ${fmt.format(ctx.catalog.total)}`));
}

function renderEmpty() {
  const box = clear($id("empty"));
  const filters = activeFilters(state);
  const parts = [h("h2", {}, "No cards match")];
  const actions = [];
  const suggestions = filters
    .map((f) => ({ f, n: applyFilters(ctx.catalog, withoutFilter(state, f), searchIds).length }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, 3);
  if (suggestions.length) {
    parts.push(h("p", { class: "muted" }, suggestions.map((x) => `Without “${filterLabel(x.f)}” there ${x.n === 1 ? "is 1 match" : `are ${fmt.format(x.n)} matches`}.`).join(" ")));
    for (const x of suggestions) actions.push(h("button", { type: "button", class: "btn", onclick: () => commit(withoutFilter(state, x.f)) }, `Remove ${filterLabel(x.f)}`));
  } else if (state.q) {
    parts.push(h("p", { class: "muted" }, "Nothing contains all of these words. Search matches names, card numbers and effect text, in English or Japanese."));
  }
  if (state.q) actions.push(h("button", { type: "button", class: "btn", onclick: () => commit({ q: "" }) }, "Clear search"));
  if (filters.length) actions.push(h("button", { type: "button", class: "link-btn", onclick: () => commit(clearFilters(state)) }, "Clear all filters"));
  box.append(...parts, h("div", { class: "empty-actions" }, actions));
}

// ---------------------------------------------------------------- events

function toggleIn(array, value) {
  return array.includes(value) ? array.filter((x) => x !== value) : [...array, value].sort();
}

function bind() {
  const searchInput = $id("search");
  searchInput.addEventListener("input", () => commit({ q: searchInput.value }, { push: false }));
  $id("f-colors").addEventListener("click", (e) => {
    const btn = e.target.closest(".color-btn");
    if (btn) commit({ colors: toggleIn(state.colors, btn.dataset.color) });
  });
  $id("f-review").addEventListener("click", (e) => {
    const btn = e.target.closest(".flag-btn");
    if (btn) commit({ flags: toggleIn(state.flags, btn.dataset.flag) });
  });
  for (const key of ["cost", "type", "set", "family", "format"]) $id(`f-${key}`).addEventListener("change", (e) => commit({ [key]: e.target.value }));
  $id("sort").addEventListener("change", (e) => commit({ sort: e.target.value, dir: "asc" }));
  $id("dir").addEventListener("click", () => commit({ dir: state.dir === "asc" ? "desc" : "asc" }, { resetScroll: false }));
  $id("thead").addEventListener("click", (e) => {
    const btn = e.target.closest(".th-btn");
    if (!btn) return;
    const key = btn.dataset.sort;
    commit(state.sort === key ? { dir: state.dir === "asc" ? "desc" : "asc" } : { sort: key, dir: "asc" });
  });
  $id("view-table").addEventListener("click", () => setView("table"));
  $id("view-grid").addEventListener("click", () => setView("grid"));

  const toggle = $id("images-toggle");
  toggle.checked = thumbs;
  toggle.disabled = !imagesAllowed();
  if (!imagesAllowed()) $id("images-opt").title = "Images are switched off (IMAGES_ENABLED in config.js)";
  toggle.addEventListener("change", () => {
    thumbs = toggle.checked && imagesAllowed();
    setThumbnails(thumbs);
    list.reset();
  });

  $id("spacer").addEventListener("click", (e) => {
    const add = e.target.closest(".add-btn");
    if (add) {
      const card = ctx.catalog.byId.get(Number(add.closest("[data-id]").dataset.id));
      addToActive(card, add.dataset.addNumber);
      return;
    }
    if (e.target.closest("a")) {
      selId = Number(e.target.closest("[data-id]").dataset.id); // the link navigates
      return;
    }
    const item = e.target.closest("[data-id]");
    if (item) {
      selId = Number(item.dataset.id);
      location.hash = `#/card/${selId}`;
    }
  });

  const openBtn = $id("filters-open");
  const sheet = (open) => {
    $id("filters").classList.toggle("open", open);
    $id("filters-backdrop").hidden = !open;
    openBtn.setAttribute("aria-expanded", String(open));
  };
  openBtn.addEventListener("click", () => sheet(true));
  $id("filters-close").addEventListener("click", () => sheet(false));
  $id("filters-backdrop").addEventListener("click", () => sheet(false));
  mobileQuery.addEventListener("change", () => {
    sheet(false);
    relayout();
  });
  new ResizeObserver(() => relayout()).observe($id("scroller"));
}

function setView(view) {
  if (state.view !== view) commit({ view }, { resetScroll: false });
}

function selectId(id, reveal = true) {
  if (id === selId) return;
  selId = id;
  list.reset();
  if (reveal) list.reveal(results.findIndex((c) => c.id === id));
}

// ---------------------------------------------------------------- actions (shortcuts.js)

export const actions = {
  focusSearch() {
    $id("search").focus();
    $id("search").select();
  },
  move(delta) {
    if (!results.length) return;
    const at = results.findIndex((c) => c.id === selId);
    const next = at < 0 ? (delta > 0 ? 0 : results.length - 1) : Math.min(results.length - 1, Math.max(0, at + delta));
    selectId(results[next].id);
  },
  /** Highlight a card in the list (the detail panel keeps the list in step). */
  select(id) {
    const inList = results.some((c) => c.id === id);
    selectId(inList ? id : null, inList);
  },
  openSelected() {
    if (selId !== null) location.hash = `#/card/${selId}`;
  },
  toggleView() {
    setView(state.view === "table" ? "grid" : "table");
  },
  /** Esc: close the filter sheet, else clear the search, else drop the selection. Returns true if it did something. */
  escape() {
    if ($id("filters").classList.contains("open")) {
      $id("filters-close").click();
      return true;
    }
    const input = $id("search");
    if (state.q) {
      commit({ q: "" }, { push: false });
      return true;
    }
    if (document.activeElement === input) {
      input.blur();
      return true;
    }
    if (selId !== null) {
      selectId(null);
      return true;
    }
    return false;
  },
};

// ---------------------------------------------------------------- registration

export function initBrowse(context) {
  ctx = context;
  thumbs = thumbnailsOn();
  buildControls(ctx.catalog);
  buildHead();
  list = new VirtualList($id("scroller"), $id("spacer"), (i) => (state.view === "grid" ? renderTile(i) : renderRow(i)));
  bind();
  register("browse", {
    el: $id("view-browse"),
    show(route) {
      const parsed = parseState(route.query);
      if (!ready || serializeState(parsed) !== serializeState(state)) {
        state = parsed;
        ready = true;
        refresh({ resetScroll: true });
      }
    },
  });
}

/** Counts used by the debug line and the docs. */
export function resultCount() {
  return results.length;
}
