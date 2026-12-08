// Tiny DOM helpers. No innerHTML with data: text goes through textContent.

export const $ = (selector, root = document) => root.querySelector(selector);

/** h("div", {class: "x", onclick: fn}, child, "text") */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value == null) continue;
    if (key.startsWith("on") && typeof value === "function") {
      el.addEventListener(key.slice(2), value);
    } else if (key === "class") {
      el.className = value;
    } else if (key === "dataset") {
      Object.assign(el.dataset, value);
    } else if (value === true) {
      el.setAttribute(key, "");
    } else {
      el.setAttribute(key, String(value));
    }
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function clear(el) {
  el.replaceChildren();
  return el;
}

export const fmt = new Intl.NumberFormat("en-US");

// Rarity families for the badge colour (BSS_app: X orange, R red, U blue, C grey; M purple and promos teal added here).
const RARITY_FAMILY = {
  X: "x", AX: "x", NX: "x", GX: "x", CX: "x", TX: "x", PX: "x", PXV: "x", X10TH: "x", XHOLO: "x", XM: "x", XPARA: "x", XPARA_FW: "x",
  R: "r", TR: "r",
  U: "u",
  C: "c",
  M: "m", LM: "m", EX: "m", SAGA: "m", SJ: "m", KA: "m", KF: "m",
  P: "p", CP: "p", PB: "p", PCR: "p",
};

/** A rarity badge; unknown codes get the neutral style, a missing code a muted dash. */
export function rarityBadge(code) {
  if (!code) return h("span", { class: "muted" }, "–");
  return h("span", { class: `rar rar-${RARITY_FAMILY[code] || "none"}` }, code);
}

/** "2026-12-05T20:21:09Z" -> "5 Dec 2026, 20:21 UTC" */
export function formatBuilt(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const date = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
  return `${date}, ${time} UTC`;
}

/**
 * Legality badges (ADR 0017). Text, not colour alone: "Standard", "Eternal", "Banned",
 * "Limited n" or "Unlimited". A banned card shows only the mark.
 */
export function legalityBadges(card) {
  const out = [];
  if (card.banned) {
    out.push(h("span", { class: "lg lg-banned", title: "Banned in every format: it cannot be played" }, "Banned"));
  } else {
    if (card.legal.standard) out.push(h("span", { class: "lg lg-std", title: "Legal in the Standard format" }, "Standard"));
    out.push(h("span", { class: "lg lg-eter", title: "Legal in the Eternal format" }, "Eternal"));
    if (card.mark === "limited") out.push(h("span", { class: "lg lg-limit", title: `A deck may hold at most ${card.maxCopies} copies` }, `Limited ${card.maxCopies}`));
    if (card.mark === "unlimited") out.push(h("span", { class: "lg lg-unl", title: "A deck may hold any number of copies" }, "Unlimited"));
  }
  return h("span", { class: "lgs" }, out);
}
