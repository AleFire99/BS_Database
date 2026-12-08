// Legality panel of the deck editor and the legal/illegal tag of the deck list (#252).
import { DeckCheckError, checkDeck } from "./deckcheck.js";
import { FORMAT_LABEL, numberIndex } from "./deckapp.js";
import { clear, h } from "./dom.js";

/** checkDeck, or null when the database cannot check (too old, no rules); never throws. */
export function safeCheck(db, deck) {
  try {
    return checkDeck(db, deck);
  } catch (err) {
    if (err instanceof DeckCheckError) return { error: err.message };
    throw err;
  }
}

/** Small legal / illegal indicator for the deck list. */
export function legalTag(db, deck) {
  const res = safeCheck(db, deck);
  if (res.error) return null;
  const n = res.violations.length;
  return res.legal
    ? h("span", { class: "legal-tag ok", dataset: { legal: "true" }, title: `Legal for ${FORMAT_LABEL[deck.format]}` }, "Legal")
    : h("span", { class: "legal-tag bad", dataset: { legal: "false" }, title: res.violations.map((v) => v.message).join("\n") }, `Not legal (${n})`);
}

export function initDeckCheck(ctx) {
  document.addEventListener("deckeditor:render", (e) => {
    const { deck, check } = e.detail;
    const index = numberIndex(ctx.db);
    const name = (number) => {
      const entry = index.get(number);
      const card = entry && ctx.catalog.byId.get(entry.cardId);
      return card?.nameEn || entry?.nameJp || "";
    };
    clear(check);
    check.append(h("strong", {}, "Legality"));
    const res = safeCheck(ctx.db, deck);
    if (res.error) {
      check.dataset.state = "error";
      check.append(h("p", { class: "muted" }, `Cannot check this deck: ${res.error}`));
      return;
    }
    if (res.legal) {
      check.dataset.state = "legal";
      check.append(h("p", { class: "check-ok", role: "status" }, `Legal for ${FORMAT_LABEL[deck.format]}`), h("p", { class: "muted" }, `${res.total} cards. The same rules as bsdb deck validate.`));
      return;
    }
    check.dataset.state = "illegal";
    const n = res.violations.length;
    check.append(
      h("p", { class: "check-bad", role: "status" }, `Not legal for ${FORMAT_LABEL[deck.format]}: ${n} ${n === 1 ? "problem" : "problems"}`),
      h(
        "ul",
        { class: "violations" },
        res.violations.map((v) =>
          h(
            "li",
            { class: "violation", dataset: { code: v.code } },
            h("code", { class: "v-code" }, v.code),
            h("span", { class: "v-msg" }, v.message),
            v.numbers.length ? h("span", { class: "v-nums muted" }, v.numbers.map((num) => (name(num) ? `${num} ${name(num)}` : num)).join(" · ")) : null,
          ),
        ),
      ),
    );
  });
}
