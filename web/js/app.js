// Entry point: load the database, show progress and errors, start the router.
import { initBrowse } from "./browse.js";
import { ATTRIBUTION, GITHUB_REPO, ISSUES_URL } from "./config.js";
import { loadCatalog } from "./data.js";
import { initDeckHeader } from "./deckapp.js";
import { initDeckCheck } from "./deckcheckview.js";
import { initDeckEditor } from "./deckedit.js";
import { initDeckList } from "./decklist.js";
import { initDetail } from "./detail.js";
import { LoadError, loadDatabase } from "./db.js";
import { clear, fmt, formatBuilt, h } from "./dom.js";
import { setContext, start } from "./router.js";
import { initSetView } from "./setview.js";
import { buildSearchIndex } from "./search.js";
import { initShortcuts } from "./shortcuts.js";
import { initTheme } from "./theme.js";

const $id = (id) => document.getElementById(id);
const tick = () => new Promise((resolve) => setTimeout(resolve, 0));
const mb = (bytes) => (bytes / 1e6).toFixed(1);

function fillChrome() {
  $id("attribution").textContent = ATTRIBUTION;
  $id("takedown").href = ISSUES_URL;
  $id("repo").href = GITHUB_REPO;
}

function setProgress({ loaded, total, exact }) {
  const pct = Math.min(100, Math.round((loaded / total) * 100));
  $id("progress").setAttribute("aria-valuenow", String(pct));
  $id("progress-bar").style.width = `${pct}%`;
  $id("progress-text").textContent = `${mb(loaded)} of ${exact ? "" : "about "}${mb(total)} MB`;
  $id("progress-pct").textContent = `${pct}%`;
}

function setPhase(title, text) {
  $id("state-title").textContent = title;
  if (text) $id("state-text").textContent = text;
}

function showError(err) {
  const known = err instanceof LoadError;
  $id("state").classList.add("is-error");
  $id("progress").hidden = true;
  document.querySelector(".progress-meta").hidden = true;
  setPhase(
    known && err.kind === "schema" ? "This database does not match the page" : known && err.kind === "unsupported" ? "This browser is not supported" : "The database could not be loaded",
    known ? err.message : "Something unexpected went wrong.",
  );
  const actions = clear($id("state-actions"));
  if (!known || err.kind === "fetch" || err.kind === "decompress") {
    actions.append(h("button", { type: "button", class: "btn primary", onclick: () => location.reload() }, "Retry"));
  }
  const detail = known ? err.detail : String(err?.stack || err);
  if (detail) actions.append(h("pre", { class: "detail mono" }, detail));
  console.error(err);
}

async function main() {
  initTheme();
  fillChrome();
  try {
    const loaded = await loadDatabase(setProgress);
    const { db, meta, timings, sizes } = loaded;

    setPhase("Preparing search", "Building the search text for every card.");
    $id("progress-bar").style.width = "100%";
    await tick();
    const searchMs = buildSearchIndex(db);
    const catalog = loadCatalog(db);
    const ctx = { db, meta, catalog };

    const chip = $id("db-chip");
    chip.textContent = `DB ${meta.dataVersion} · built ${formatBuilt(meta.builtAt)}`;
    chip.hidden = false;
    $id("footer-built").textContent = `Database ${meta.dataVersion}, built ${formatBuilt(meta.builtAt)}, schema ${meta.schemaVersion}.`;

    const ms = (n) => `${Math.round(n)} ms`;
    const line =
      `download ${ms(timings.download)} (${mb(sizes.compressed)} MB) · gunzip ${ms(timings.decompress)} (${mb(sizes.raw)} MB) · open ${ms(timings.open)} · ` +
      `search text ${ms(searchMs)} · catalog ${ms(catalog.loadMs)} · ${fmt.format(catalog.total)} cards`;
    const debug = $id("debug");
    debug.textContent = line;
    debug.hidden = false;
    console.info("[bsdb]", line);
    window.bsdb = { ...ctx, timings: { ...timings, searchMs, catalogMs: catalog.loadMs } };

    setContext(ctx);
    initBrowse(ctx);
    initDetail(ctx);
    initSetView(ctx);
    initDeckList(ctx);
    initDeckCheck(ctx);
    initDeckEditor(ctx);
    initDeckHeader();
    initShortcuts();
    $id("state").hidden = true;
    start();
  } catch (err) {
    showError(err);
  }
}

main();
