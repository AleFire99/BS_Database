// Deck editor (#/deck/<id>): header, cards grouped by type and sorted by cost and number, counts, unknown numbers.
import { exportDeckFile } from "./deckio.js";
import { FORMATS } from "./deckstore.js";
import { FORMAT_LABEL, notify, numberIndex, store, totalCards } from "./deckapp.js";
import { toast } from "./dialogs.js";
import { clear, h, legalityBadges } from "./dom.js";
import { register } from "./router.js";

function colorDots(card) {
  return h("span", { class: "dots", title: card.colors.join(" / ") || "no colour" }, card.colors.length ? card.colors.map((c) => h("span", { class: `dot c-${c}` })) : h("span", { class: "muted" }, "–"), h("span", { class: "sr-only" }, card.colors.join(", ")));
}

export function initDeckEditor(ctx) {
  const el = document.getElementById("view-deck");
  let deckId = null;
  const index = () => numberIndex(ctx.db);

  const mutate = (fn, focus) => {
    fn();
    notify();
    renderCards(focus);
  };

  function counter(deck, number, label) {
    const n = deck.cards[number];
    const btn = (act, text, aria, delta) =>
      h("button", { type: "button", class: "step", "aria-label": aria, dataset: { number, act }, onclick: () => mutate(() => store.addCard(deckId, number, delta), delta > 0 || n + delta > 0 ? { number, act } : null) }, text);
    return h(
      "span",
      { class: "counter" },
      btn("dec", "−", `Remove one copy of ${label}`, -1),
      h("span", { class: "n", "aria-label": `${n} copies of ${label}` }, String(n)),
      btn("inc", "+", `Add one copy of ${label}`, 1),
      h("button", { type: "button", class: "step rm", "aria-label": `Remove ${label} from the deck`, dataset: { number, act: "rm" }, onclick: () => mutate(() => store.setCount(deckId, number, 0), null) }, "×"),
    );
  }

  function knownRow(deck, number, card, entry) {
    const label = card.nameEn || entry.nameJp || number;
    return h(
      "li",
      { class: "deck-row", dataset: { number } },
      h("span", { class: "mono muted dr-num" }, number),
      h("span", { class: "dr-name" }, h("a", { href: `#/card/${card.id}`, class: card.nameEn ? "" : "missing" }, card.nameEn || entry.nameJp || "No name"), card.nameEn ? null : h("span", { class: "muted", lang: "ja" }, " (JP)")),
      h("span", { class: "dr-cost num", title: "Cost" }, h("span", { class: "sr-only" }, "Cost "), String(card.cost)),
      colorDots(card),
      h("span", { class: "dr-leg" }, legalityBadges(card)),
      counter(deck, number, label),
    );
  }

  function groups(deck) {
    const byType = new Map();
    const unknown = [];
    for (const number of Object.keys(deck.cards)) {
      const entry = index().get(number);
      const card = entry && ctx.catalog.byId.get(entry.cardId);
      if (!card) {
        unknown.push(number);
        continue;
      }
      if (!byType.has(card.typeId)) byType.set(card.typeId, []);
      byType.get(card.typeId).push({ number, card, entry });
    }
    const out = [];
    for (const type of ctx.catalog.types) {
      const items = byType.get(type.id);
      if (!items) continue;
      items.sort((a, b) => a.card.cost - b.card.cost || a.number.localeCompare(b.number));
      const n = items.reduce((s, i) => s + deck.cards[i.number], 0);
      out.push(h("section", { class: "deck-group", dataset: { type: type.code } }, h("h3", {}, `${type.name} `, h("span", { class: "muted" }, `(${n})`)), h("ul", { class: "deck-rows" }, items.map((i) => knownRow(deck, i.number, i.card, i.entry)))));
    }
    if (unknown.length) {
      unknown.sort();
      out.push(
        h(
          "section",
          { class: "deck-group deck-unknown", dataset: { type: "unknown" } },
          h("h3", {}, "Not in this database "),
          h("p", { class: "warn-note", role: "note" }, "These card numbers are not in this database (a typo, or a card newer than the database). They stay in the deck and in the export."),
          h(
            "ul",
            { class: "deck-rows" },
            unknown.map((number) =>
              h("li", { class: "deck-row", dataset: { number } }, h("span", { class: "mono dr-num" }, number), h("span", { class: "dr-name muted" }, "Unknown card number"), h("span", { class: "tag" }, "Unknown"), counter(deck, number, number)),
            ),
          ),
        ),
      );
    }
    return out;
  }

  const nameInput = h("input", { class: "deck-title", type: "text", "aria-label": "Deck name", maxlength: "80", spellcheck: "false", autocomplete: "off" });
  const total = h("span", { class: "deck-total", "aria-live": "polite" });
  const seg = h("div", { class: "seg", role: "group", "aria-label": "Format" }, FORMATS.map((f) => h("button", { type: "button", dataset: { format: f }, "aria-pressed": "false", onclick: () => mutate(() => store.setFormat(deckId, f)) }, FORMAT_LABEL[f])));
  const activeBtn = h("button", { type: "button", class: "btn", id: "deck-set-active", onclick: () => { store.setActive(deckId); notify(); renderCards(); toast("This is now the active deck"); } }, "Set active");
  const exportBtn = h("button", { type: "button", class: "btn", id: "deck-export", onclick: () => exportDeckFile(store.getDeck(deckId)) }, "Export .toml");
  const body = h("div", { class: "deck-body" });
  // Filled by the validation task (#252): it listens to "deckeditor:render".
  const check = h("section", { id: "deck-check", class: "deck-check", "aria-label": "Deck legality", dataset: { state: "pending" } }, h("strong", {}, "Legality"), h("p", { class: "muted" }, "Validation coming."));

  nameInput.addEventListener("change", () => {
    const name = nameInput.value.trim();
    if (!name) {
      nameInput.value = store.getDeck(deckId).name;
      return;
    }
    store.renameDeck(deckId, name);
    notify();
    document.title = `${name} · BS Database`;
  });
  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") nameInput.blur();
  });

  function renderCards(focus = null) {
    const deck = store.getDeck(deckId);
    if (!deck) return;
    total.textContent = `${totalCards(deck)} cards`;
    for (const b of seg.children) b.setAttribute("aria-pressed", String(b.dataset.format === deck.format));
    const active = store.getActive();
    activeBtn.hidden = active?.id === deckId;
    clear(body);
    if (!Object.keys(deck.cards).length) {
      body.append(h("div", { class: "empty deck-empty" }, h("h2", {}, "This deck is empty"), h("p", { class: "muted" }, "Make it the active deck, then use the + button in the card list or on a card."), h("a", { class: "btn primary", href: "#/" }, "Browse cards")));
    } else {
      body.append(...groups(deck));
    }
    if (focus) body.querySelector(`[data-number="${CSS.escape(focus.number)}"][data-act="${focus.act}"]`)?.focus();
    document.dispatchEvent(new CustomEvent("deckeditor:render", { detail: { deck, check } }));
  }

  const shell = h(
    "div",
    { class: "deck-shell" },
    h("a", { class: "back", href: "#/decks" }, "← Decks"),
    h("div", { class: "deck-top" }, nameInput, h("div", { class: "deck-top-row" }, seg, total, h("span", { class: "spacer" }), activeBtn, exportBtn)),
    h("div", { class: "deck-cols" }, body, check),
  );
  const missing = h("div", { class: "deck-missing", hidden: true }, h("a", { class: "back", href: "#/decks" }, "← Decks"), h("div", { class: "placeholder" }, h("h1", {}, "Deck not found"), h("p", { class: "muted" }, "This browser has no deck with that id. It may have been deleted.")));
  el.append(shell, missing);

  register("deck", {
    el,
    show(route) {
      deckId = route.id;
      const deck = store.getDeck(deckId);
      shell.hidden = !deck;
      missing.hidden = !!deck;
      if (!deck) return;
      nameInput.value = deck.name;
      document.title = `${deck.name} · BS Database`;
      renderCards();
    },
    hide() {
      document.title = "BS Database: Japanese Battle Spirits card database";
    },
  });
}
