// Deck list view (#/decks): cards in the BSS_app DeckItem layout, with new, import, rename, duplicate, delete, export.
import { legalTag } from "./deckcheckview.js";
import { exportDeckFile, readDeckFile } from "./deckio.js";
import { FORMAT_LABEL, newDeckDialog, notify, numberIndex, store, totalCards } from "./deckapp.js";
import { askDialog, confirmDialog, toast } from "./dialogs.js";
import { clear, h } from "./dom.js";
import { go, register } from "./router.js";

/** Colour and type counts of the known cards, plus the average cost, for the list card. */
function stats(deck, ctx) {
  const index = numberIndex(ctx.db);
  const colors = new Map();
  const types = new Map();
  let costSum = 0;
  let known = 0;
  for (const [number, n] of Object.entries(deck.cards)) {
    const entry = index.get(number);
    const card = entry && ctx.catalog.byId.get(entry.cardId);
    if (!card) continue;
    known += n;
    costSum += card.cost * n;
    types.set(card.typeName, (types.get(card.typeName) || 0) + n);
    for (const c of card.colors) colors.set(c, (colors.get(c) || 0) + n);
  }
  return { colors: [...colors].sort((a, b) => b[1] - a[1]), types: [...types].sort((a, b) => b[1] - a[1]), avg: known ? costSum / known : null };
}

function deckItem(deck, ctx, active, actions) {
  const total = totalCards(deck);
  const s = stats(deck, ctx);
  const btn = (label, onclick, extra = "") => h("button", { type: "button", class: `btn small ${extra}`.trim(), "aria-label": `${label} deck ${deck.name}`, onclick }, label);
  return h(
    "li",
    { class: `deck-item${active ? " is-active" : ""}`, dataset: { deckId: deck.id } },
    h(
      "div",
      { class: "deck-head" },
      h("a", { class: "deck-name", href: `#/deck/${deck.id}` }, deck.name),
      active ? h("span", { class: "tag-active", title: "New cards are added to this deck" }, "Active") : null,
      legalTag(ctx.db, deck),
      h("span", { class: "deck-count" }, `${total} ${total === 1 ? "card" : "cards"}`),
    ),
    h(
      "div",
      { class: "deck-meta" },
      h("span", { class: "chip" }, FORMAT_LABEL[deck.format]),
      s.colors.map(([c, n]) => h("span", { class: "color-chip", title: `${n} cards` }, h("span", { class: `dot c-${c}` }), String(n))),
      s.avg === null ? null : h("span", { class: "muted", title: "Average cost of the cards found in the database" }, `⬡ ${s.avg.toFixed(1)}`),
      s.types.map(([t, n]) => h("span", { class: "muted" }, `${t} ${n}`)),
    ),
    h("div", { class: "deck-date muted" }, `Updated ${new Date(deck.updated).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`),
    h(
      "div",
      { class: "deck-actions" },
      active ? null : btn("Set active", () => actions.setActive(deck)),
      btn("Rename", () => actions.rename(deck)),
      btn("Duplicate", () => actions.duplicate(deck)),
      btn("Export", () => exportDeckFile(deck)),
      btn("Delete", () => actions.remove(deck), "danger"),
    ),
  );
}

export function initDeckList(ctx) {
  const el = document.getElementById("view-decks");
  const list = h("ul", { class: "deck-list", "aria-label": "Decks" });
  const message = h("div", { class: "deck-msg", role: "alert", hidden: true });
  const file = h("input", { type: "file", id: "deck-import", accept: ".toml,text/plain,application/toml", class: "sr-only", tabindex: "-1", "aria-hidden": "true" });
  const empty = h("div", { class: "empty deck-empty", hidden: true }, h("h2", {}, "No decks yet"), h("p", { class: "muted" }, "Create a deck, or import a .toml deck file. Cards are added with the + button in the card list and on each card."));

  const showError = (text) => {
    message.textContent = text;
    message.hidden = !text;
  };

  const actions = {
    setActive(deck) {
      store.setActive(deck.id);
      notify();
      render();
    },
    async rename(deck) {
      const v = await askDialog({ title: "Rename deck", confirm: "Rename", fields: [{ key: "name", label: "Name", value: deck.name }] });
      if (v) {
        store.renameDeck(deck.id, v.name);
        notify();
        render();
      }
    },
    duplicate(deck) {
      const copy = store.duplicateDeck(deck.id);
      notify();
      render();
      toast(`Duplicated as ${copy.name}`, { href: `#/deck/${copy.id}`, label: "Open deck" });
    },
    async remove(deck) {
      if (await confirmDialog({ title: `Delete ${deck.name}?`, text: `The deck and its ${totalCards(deck)} cards are removed from this browser. Export it first if you want to keep a copy.` })) {
        store.deleteDeck(deck.id);
        notify();
        render();
      }
    },
  };

  function render() {
    const decks = store.listDecks().sort((a, b) => b.updated.localeCompare(a.updated));
    const active = store.getActive();
    clear(list).append(...decks.map((d) => deckItem(d, ctx, active?.id === d.id, actions)));
    list.hidden = decks.length === 0;
    empty.hidden = decks.length !== 0;
  }

  file.addEventListener("change", async () => {
    showError("");
    for (const f of file.files) {
      try {
        const parsed = await readDeckFile(f);
        const deck = store.createDeck(parsed.name, parsed.format, parsed.cards);
        notify();
        toast(`Imported ${deck.name} (${totalCards(deck)} cards)`, { href: `#/deck/${deck.id}`, label: "Open deck" });
      } catch (err) {
        showError(`${f.name}: ${err.name === "DeckTomlError" ? err.message : `could not read the file (${err.message})`}`);
      }
    }
    file.value = "";
    render();
  });

  el.append(
    h(
      "div",
      { class: "deck-bar" },
      h("h1", { class: "page-title" }, "Decks"),
      h("span", { class: "spacer" }),
      h("button", { type: "button", class: "btn", id: "deck-import-btn", onclick: () => file.click() }, "Import .toml"),
      h(
        "button",
        {
          type: "button",
          class: "btn primary",
          id: "deck-new",
          onclick: async () => {
            const deck = await newDeckDialog();
            if (deck) go(`#/deck/${deck.id}`);
          },
        },
        "New deck",
      ),
    ),
    file,
    message,
    empty,
    list,
  );

  register("decks", {
    el,
    show() {
      showError("");
      render();
      document.title = "Decks · BS Database";
    },
    hide() {
      document.title = "BS Database: Japanese Battle Spirits card database";
    },
  });
}
