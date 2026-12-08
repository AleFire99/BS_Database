// Deck store: decks in localStorage (key bsdb.decks.v1), no DOM.
// Shape: {version: 1, decks: [{id, name, format, cards: {number: count}, created, updated}], active: id|null}

export const STORAGE_KEY = "bsdb.decks.v1";
export const CORRUPT_KEY = "bsdb.decks.v1.corrupt";
export const FORMATS = ["standard", "eternal"];

function newId() {
  const c = globalThis.crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  return `d${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
}

function now() {
  return new Date().toISOString();
}

function empty() {
  return { version: 1, decks: [], active: null };
}

function validState(s) {
  return (
    s !== null &&
    typeof s === "object" &&
    s.version === 1 &&
    Array.isArray(s.decks) &&
    s.decks.every(
      (d) =>
        d &&
        typeof d.id === "string" &&
        typeof d.name === "string" &&
        FORMATS.includes(d.format) &&
        d.cards !== null &&
        typeof d.cards === "object"
    )
  );
}

function checkFormat(format) {
  if (!FORMATS.includes(format)) {
    throw new Error(`format must be one of ${FORMATS.join(", ")} (got ${JSON.stringify(format)})`);
  }
}

const clone = (d) => JSON.parse(JSON.stringify(d));

export function createDeckStore(storage = globalThis.localStorage) {
  let state = load();

  function load() {
    let raw = null;
    try {
      raw = storage.getItem(STORAGE_KEY);
    } catch {
      return empty();
    }
    if (raw === null) return empty();
    try {
      const parsed = JSON.parse(raw);
      if (validState(parsed)) {
        if (parsed.active !== null && !parsed.decks.some((d) => d.id === parsed.active)) {
          parsed.active = null;
        }
        return parsed;
      }
    } catch {
      // fall through to the backup
    }
    try {
      storage.setItem(CORRUPT_KEY, raw);
      storage.removeItem(STORAGE_KEY);
    } catch {
      // storage unavailable: keep going in memory
    }
    return empty();
  }

  function save() {
    storage.setItem(STORAGE_KEY, JSON.stringify(state));
  }

  function find(id) {
    const deck = state.decks.find((d) => d.id === id);
    if (!deck) throw new Error(`no deck with id ${id}`);
    return deck;
  }

  function touch(deck) {
    deck.updated = now();
    save();
    return clone(deck);
  }

  return {
    listDecks: () => state.decks.map(clone),
    getDeck: (id) => {
      const d = state.decks.find((x) => x.id === id);
      return d ? clone(d) : null;
    },
    createDeck(name, format = "standard", cards = {}) {
      checkFormat(format);
      const t = now();
      const deck = { id: newId(), name: String(name), format, cards: { ...cards }, created: t, updated: t };
      state.decks.push(deck);
      if (state.active === null) state.active = deck.id;
      save();
      return clone(deck);
    },
    renameDeck(id, name) {
      const deck = find(id);
      deck.name = String(name);
      return touch(deck);
    },
    duplicateDeck(id, name) {
      const src = find(id);
      const t = now();
      const deck = {
        id: newId(),
        name: name === undefined ? `${src.name} (copy)` : String(name),
        format: src.format,
        cards: { ...src.cards },
        created: t,
        updated: t,
      };
      state.decks.push(deck);
      save();
      return clone(deck);
    },
    deleteDeck(id) {
      find(id);
      state.decks = state.decks.filter((d) => d.id !== id);
      if (state.active === id) state.active = state.decks.length ? state.decks[0].id : null;
      save();
    },
    setFormat(id, format) {
      checkFormat(format);
      const deck = find(id);
      deck.format = format;
      return touch(deck);
    },
    setCount(id, number, count) {
      if (!Number.isInteger(count) || count < 0) throw new Error(`count must be an integer >= 0 (got ${count})`);
      const deck = find(id);
      if (count === 0) delete deck.cards[number];
      else deck.cards[number] = count;
      return touch(deck);
    },
    addCard(id, number, delta = 1) {
      const deck = find(id);
      const next = Math.max(0, (deck.cards[number] || 0) + delta);
      if (next === 0) delete deck.cards[number];
      else deck.cards[number] = next;
      return touch(deck);
    },
    getActive: () => {
      const d = state.decks.find((x) => x.id === state.active);
      return d ? clone(d) : null;
    },
    setActive(id) {
      if (id !== null) find(id);
      state.active = id;
      save();
    },
  };
}
