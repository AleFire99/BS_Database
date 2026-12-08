// Deck file (TOML subset of the CLI format, docs/architecture/deck.md): parse and serialize.

export const FORMATS = ["standard", "eternal"];

export class DeckTomlError extends Error {
  constructor(message, line = null) {
    super(line === null ? message : `line ${line}: ${message}`);
    this.name = "DeckTomlError";
    this.line = line;
  }
}

const BASIC_STRING = /^"((?:[^"\\\n]|\\.)*)"/;
const ESCAPES = { b: "\b", t: "\t", n: "\n", f: "\f", r: "\r", '"': '"', "\\": "\\" };

function unescapeBasic(body, line) {
  let out = "";
  for (let i = 0; i < body.length; i++) {
    const ch = body[i];
    if (ch !== "\\") {
      out += ch;
      continue;
    }
    const next = body[++i];
    if (next in ESCAPES) out += ESCAPES[next];
    else if (next === "u" || next === "U") {
      const len = next === "u" ? 4 : 8;
      const hex = body.slice(i + 1, i + 1 + len);
      if (hex.length !== len || !/^[0-9a-fA-F]+$/.test(hex)) {
        throw new DeckTomlError("invalid unicode escape", line);
      }
      try {
        out += String.fromCodePoint(parseInt(hex, 16));
      } catch {
        throw new DeckTomlError("invalid unicode escape", line);
      }
      i += len;
    } else throw new DeckTomlError(`invalid escape \\${next ?? ""}`, line);
  }
  return out;
}

/** Read a basic string or bare key at the start of `s`; returns [value, rest]. */
function readKey(s, line) {
  const m = BASIC_STRING.exec(s);
  if (m) return [unescapeBasic(m[1], line), s.slice(m[0].length)];
  const b = /^[A-Za-z0-9_-]+/.exec(s);
  if (b) return [b[0], s.slice(b[0].length)];
  throw new DeckTomlError("expected a key (quoted string or bare key)", line);
}

function endOfLine(rest, line) {
  const r = rest.trim();
  if (r !== "" && !r.startsWith("#")) throw new DeckTomlError(`unexpected text after value: ${r}`, line);
}

/** Parse deck TOML text into {format, cards}; throw DeckTomlError. */
export function parseDeckToml(text) {
  let format = null;
  const cards = {};
  let section = "root";
  let sawCards = false;
  const lines = String(text).replace(/^﻿/, "").split(/\r\n|\n|\r/);
  lines.forEach((raw, idx) => {
    const line = idx + 1;
    const s = raw.trim();
    if (s === "" || s.startsWith("#")) return;
    if (s.startsWith("[")) {
      const m = /^\[\s*([A-Za-z0-9_-]+)\s*\](.*)$/.exec(s);
      if (!m) throw new DeckTomlError("invalid table header", line);
      if (m[1] !== "cards") throw new DeckTomlError(`unknown table [${m[1]}] (only [cards])`, line);
      if (sawCards) throw new DeckTomlError("duplicate table [cards]", line);
      endOfLine(m[2], line);
      sawCards = true;
      section = "cards";
      return;
    }
    const [key, afterKey] = readKey(s, line);
    const eq = /^\s*=\s*(.*)$/.exec(afterKey);
    if (!eq) throw new DeckTomlError("expected '=' after the key", line);
    const value = eq[1];
    if (section === "root") {
      if (key !== "format") throw new DeckTomlError(`unknown key '${key}' (only 'format')`, line);
      if (format !== null) throw new DeckTomlError("duplicate key 'format'", line);
      const m = BASIC_STRING.exec(value);
      if (!m) throw new DeckTomlError("'format' must be a quoted string", line);
      endOfLine(value.slice(m[0].length), line);
      const f = unescapeBasic(m[1], line);
      if (!FORMATS.includes(f)) {
        throw new DeckTomlError(`'format' must be one of ${FORMATS.join(", ")} (got ${JSON.stringify(f)})`, line);
      }
      format = f;
    } else {
      const number = key.trim();
      if (number === "") throw new DeckTomlError("empty card number in [cards]", line);
      if (Object.hasOwn(cards, number)) throw new DeckTomlError(`duplicate card number '${number}'`, line);
      const shown = value.split("#")[0].trim();
      const bad = () => new DeckTomlError(`count of '${number}' must be a positive integer (got ${shown})`, line);
      const m = /^[+-]?[0-9]+(?:_[0-9]+)*/.exec(value);
      if (!m) throw bad();
      const rest = value.slice(m[0].length);
      if (/^[.eE]/.test(rest)) throw bad();
      endOfLine(rest, line);
      const n = Number(m[0].replace(/_/g, ""));
      if (!Number.isSafeInteger(n) || n < 1) throw bad();
      cards[number] = n;
    }
  });
  if (format === null) throw new DeckTomlError(`'format' must be one of ${FORMATS.join(", ")} (got none)`);
  if (!sawCards) throw new DeckTomlError("missing [cards] table (card number = count)");
  return { format, cards };
}

function quote(s) {
  const body = s
    .replace(/\\/g, "\\\\")
    .replace(/"/g, '\\"')
    .replace(/[\u0000-\u001f\u007f]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
  return `"${body}"`;
}

/** Serialize {name?, format, cards} to the CLI deck TOML, cards sorted by number. */
export function serializeDeckToml(deck) {
  if (!FORMATS.includes(deck.format)) throw new DeckTomlError(`unknown format ${JSON.stringify(deck.format)}`);
  const out = [];
  if (deck.name) out.push(`# ${String(deck.name).replace(/[\r\n]+/g, " ")}`);
  out.push(`format = ${quote(deck.format)}`, "", "[cards]");
  const numbers = Object.keys(deck.cards).filter((n) => deck.cards[n] > 0);
  numbers.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  for (const n of numbers) out.push(`${quote(n)} = ${deck.cards[n]}`);
  return `${out.join("\n")}\n`;
}
