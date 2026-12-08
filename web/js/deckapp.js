// Shared deck plumbing: the store, the number index, "add to the active deck" and the header selector.
import { rows } from "./db.js";
import { askDialog, toast } from "./dialogs.js";
import { clear, h } from "./dom.js";
import { FORMATS, createDeckStore } from "./deckstore.js";

/** localStorage, or a memory fallback when the browser blocks it (the decks then last for this page view). */
function pickStorage() {
  try {
    const probe = "bsdb.probe";
    localStorage.setItem(probe, "1");
    localStorage.removeItem(probe);
    return localStorage;
  } catch {
    const mem = new Map();
    return { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
  }
}

export const store = createDeckStore(pickStorage());
export const FORMAT_LABEL = { standard: "Standard", eternal: "Eternal" };

/** Tell the header (and any other listener) that a deck changed. */
export function notify() {
  document.dispatchEvent(new CustomEvent("decks-changed"));
}

export const totalCards = (deck) => Object.values(deck.cards).reduce((a, b) => a + b, 0);

let numbers = null;

/** number -> {number, cardId, nameJp}; built once, on first use. */
export function numberIndex(db) {
  if (numbers) return numbers;
  const jp = new Map(rows(db, "SELECT id, name_jp AS nameJp FROM cards").map((r) => [r.id, r.nameJp]));
  numbers = new Map(rows(db, "SELECT number, card_id AS cardId FROM card_numbers").map((r) => [r.number, { number: r.number, cardId: r.cardId, nameJp: jp.get(r.cardId) || "" }]));
  return numbers;
}

export const FLIP_HINT = "A flip card is one physical card: adding either face adds that face's number, once.";

export function addTitle(card) {
  return `Add one copy of ${card.num} to the active deck. ${FLIP_HINT}`;
}

/** Create a deck from the dialog; resolves with the deck or null. */
export async function newDeckDialog(title = "New deck") {
  const v = await askDialog({
    title,
    confirm: "Create",
    fields: [
      { key: "name", label: "Name", value: "" },
      { key: "format", label: "Format", value: "standard", options: FORMATS.map((f) => [f, FORMAT_LABEL[f]]) },
    ],
  });
  if (!v) return null;
  const deck = store.createDeck(v.name, v.format);
  notify();
  return deck;
}

/** Add one copy of `number` to the active deck; with no active deck, offer to create one. */
export async function addToActive(card, number) {
  let deck = store.getActive();
  if (!deck) {
    deck = await newDeckDialog("New deck for this card");
    if (!deck) return;
    store.setActive(deck.id);
  }
  const next = store.addCard(deck.id, number, 1);
  notify();
  toast(`Added ${number} to ${next.name} (${next.cards[number]})`, { href: `#/deck/${next.id}`, label: "Open deck" });
}

/** The "+" button used on rows, tiles and the card detail. */
export function addButton(card, { text = false } = {}) {
  return h(
    "button",
    { type: "button", class: text ? "btn add-btn" : "add-btn", title: addTitle(card), "aria-label": `Add ${card.num} to the active deck`, dataset: { addNumber: card.num } },
    text ? "+ Add to deck" : "+",
  );
}

/** Header: the active-deck selector and its link. */
export function initDeckHeader() {
  const box = document.getElementById("active-deck");
  const render = () => {
    const decks = store.listDecks();
    clear(box);
    if (!decks.length) return;
    const active = store.getActive();
    const select = h("select", { id: "active-deck-select", "aria-label": "Active deck" }, decks.map((d) => h("option", { value: d.id }, `${d.name} (${totalCards(d)})`)));
    if (active) select.value = active.id;
    select.addEventListener("change", () => {
      store.setActive(select.value);
      notify();
    });
    box.append(select, active ? h("a", { class: "btn", href: `#/deck/${active.id}`, id: "active-deck-open", "aria-label": `Open the active deck, ${active.name}` }, "Open") : null);
  };
  document.addEventListener("decks-changed", render);
  render();
}
