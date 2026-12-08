// Deck validation in the browser: the rules of src/bs_database/deck/validate.py, over the same SQL (ADR 0017).
// Pure: a sql.js handle and a deck object in, a result object out. No DOM.
import { rows } from "./db.js";

export const CONTRACT_CLASS_JP = "契約";

/** Violation codes in the order the CLI reports them. */
export const CODES = ["unknown_number", "too_few_cards", "too_many_cards", "banned", "not_in_format", "too_many_copies", "contract_kinds"];

export class DeckCheckError extends Error {}

const CARD_SQL =
  "SELECT COALESCE(c.deck_name_key, c.name_jp) AS k, c.card_class_jp AS cls, l.legal AS legal, l.max_copies AS maxCopies" +
  " FROM card_numbers n JOIN cards c ON c.id = n.card_id" +
  " JOIN card_format_legality l ON l.card_id = c.id AND l.format_code = ?" +
  " WHERE n.number = ?";

const label = (g) => `${g.key} (${g.numbers.join(", ")})`;

/**
 * deck = {format, cards: {number: count}}.
 * Returns {format, total, legal, violations: [{code, message, numbers}]}; throws DeckCheckError when the
 * database has no card_format_legality view or no deck rules for the format.
 */
export function checkDeck(db, deck) {
  if (!rows(db, "SELECT 1 FROM sqlite_master WHERE type = 'view' AND name = 'card_format_legality'").length) {
    throw new DeckCheckError("the database has no card_format_legality view (needs schema >= 1.1.0)");
  }
  const rule = rows(db, "SELECT d.min_cards AS minCards, d.max_cards AS maxCards FROM deck_rules d JOIN formats f ON f.id = d.format_id WHERE f.code = ?", [deck.format])[0];
  if (!rule) throw new DeckCheckError(`the database has no deck rules for format '${deck.format}'`);
  const { minCards, maxCards } = rule;

  const unknown = [];
  const groups = new Map();
  let total = 0;
  for (const [number, count] of Object.entries(deck.cards)) {
    const row = rows(db, CARD_SQL, [deck.format, number])[0];
    if (!row) {
      unknown.push(number);
      continue;
    }
    if (!groups.has(row.k)) groups.set(row.k, { key: row.k, numbers: [], count: 0, maxCopies: null, banned: false, illegal: false, contract: false });
    const g = groups.get(row.k);
    g.numbers.push(number);
    g.count += count;
    total += count;
    if (row.maxCopies !== null) g.maxCopies = g.maxCopies === null ? row.maxCopies : Math.min(g.maxCopies, row.maxCopies);
    if (row.maxCopies === 0) g.banned = true;
    else if (!row.legal) g.illegal = true;
    if (row.cls === CONTRACT_CLASS_JP) g.contract = true;
  }

  const violations = [];
  const add = (code, message, numbers = []) => violations.push({ code, message, numbers });
  if (unknown.length) add("unknown_number", `unknown card number(s): ${unknown.join(", ")}`, unknown);
  if (total < minCards) add("too_few_cards", `the deck has ${total} cards; at least ${minCards} needed`);
  if (maxCards !== null && total > maxCards) add("too_many_cards", `the deck has ${total} cards; at most ${maxCards} allowed`);
  const ordered = [...groups.values()];
  for (const g of ordered) if (g.banned) add("banned", `banned card: ${label(g)}`, [...g.numbers]);
  for (const g of ordered) if (g.illegal && !g.banned) add("not_in_format", `not legal in ${deck.format} (no letter block icon): ${label(g)}`, [...g.numbers]);
  for (const g of ordered) {
    if (g.banned || g.maxCopies === null || g.count <= g.maxCopies) continue;
    add("too_many_copies", `${g.count} copies of ${label(g)}; at most ${g.maxCopies} allowed`, [...g.numbers]);
  }
  if (deck.format === "eternal") {
    const contracts = ordered.filter((g) => g.contract);
    if (contracts.length > 1) add("contract_kinds", `more than one kind of Contract card (Eternal allows one): ${contracts.map((g) => g.key).join(", ")}`, contracts.flatMap((g) => g.numbers));
  }
  return { format: deck.format, total, legal: violations.length === 0, violations };
}
