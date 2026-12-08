// Deck file import and export in the browser (DOM helpers).
import { parseDeckToml, serializeDeckToml } from "./decktoml.js";

/** A file-system safe name for the download. */
export function safeFileName(name) {
  const s = String(name || "deck")
    .normalize("NFKC")
    .replace(/[\\/:*?"<>|\u0000-\u001f]+/g, "_")
    .replace(/\s+/g, " ")
    .trim();
  return (s.replace(/^\.+/, "") || "deck").slice(0, 80);
}

/** Download the deck as <safe name>.toml. */
export function exportDeckFile(deck) {
  const blob = new Blob([serializeDeckToml(deck)], { type: "application/toml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${safeFileName(deck.name)}.toml`;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Read a File (from an <input type=file>) as a deck {name, format, cards}; throws DeckTomlError. */
export async function readDeckFile(file) {
  const deck = parseDeckToml(await file.text());
  return { name: file.name.replace(/\.toml$/i, ""), ...deck };
}
