// The set view (#187): one product's cards in number order, with the gaps in
// each number prefix and the duplicate numbers marked. Route: #/set/<product_id>.
import { SEVERITY_NAME } from "./data.js";
import { rows } from "./db.js";
import { clear, fmt, h, rarityBadge } from "./dom.js";
import { browseHash, register } from "./router.js";

/** Product types whose cards are numbered in one continuous series per set. */
const SERIES_TYPES = new Set(["booster", "starter", "collab"]);

const collator = new Intl.Collator("en", { numeric: true });

// ---------------------------------------------------------------- analysis (pure)

/**
 * Splits "BS42-X03" into {prefix: "BS42-X", digits: "03", suffix: ""} (prefix: everything before the
 * last numeric run). Returns null if the number has no digits.
 */
export function parseNumber(number) {
  const m = /^(.*?)(\d+)([^\d]*)$/.exec(number);
  return m ? { prefix: m[1], digits: m[2], value: Number(m[2]), suffix: m[3] } : null;
}

/** The scheme of a prefix inside its set: "" for the main series, "X", "CP", "RV"... otherwise; null if foreign. */
export function schemeOf(prefix, code) {
  if (!code || !prefix.startsWith(code)) return null;
  const rest = prefix.slice(code.length);
  if (rest === "" || rest === "-") return "";
  if (!rest.startsWith("-") && /^\d/.test(rest)) return null; // BS4 vs BS42-
  return rest.replace(/^-/, "");
}

function padded(value, width) {
  return String(value).padStart(width, "0");
}

/**
 * printings: [{number, cardId, rarity, variant}], one per printing of the product.
 * Returns {groups: [{prefix, kind, items, present, missing}], stats}. An item is
 *   {type: "card", number, cardId, rarities, variants, printings, duplicate, alsoNumbers}
 *   {type: "gap", number, prev, next}              main series: a missing number, counted
 *   {type: "skip", from, to, count, prev, next}    X, CP, RV...: a run of missing numbers, not counted
 * kind: "main" (gaps counted), "skip" (gaps shown muted), "other" (no gap logic).
 */
export function analyse(printings, product, productType) {
  const byNumber = new Map();
  for (const p of printings) {
    if (!byNumber.has(p.number)) byNumber.set(p.number, { number: p.number, cardId: p.cardId, printings: [] });
    byNumber.get(p.number).printings.push(p);
  }
  const numbersOfCard = new Map();
  for (const e of byNumber.values()) {
    if (!numbersOfCard.has(e.cardId)) numbersOfCard.set(e.cardId, []);
    numbersOfCard.get(e.cardId).push(e.number);
  }

  const series = SERIES_TYPES.has(productType);
  const groups = new Map();
  for (const e of byNumber.values()) {
    const parsed = parseNumber(e.number);
    const prefix = parsed ? parsed.prefix : e.number;
    const scheme = parsed && series ? schemeOf(prefix, product.code) : null;
    const kind = scheme === null ? "other" : scheme === "" ? "main" : "skip";
    if (!groups.has(prefix)) groups.set(prefix, { prefix, kind, entries: [] });
    groups.get(prefix).entries.push({ ...e, parsed });
  }

  const stats = { numbers: byNumber.size, gaps: 0, skips: 0, duplicates: 0 };
  const out = [];
  for (const g of groups.values()) {
    g.entries.sort((a, b) =>
      a.parsed && b.parsed ? a.parsed.value - b.parsed.value || collator.compare(a.parsed.suffix, b.parsed.suffix) : collator.compare(a.number, b.number),
    );
    const items = [];
    const toCard = (e) => {
      const also = (numbersOfCard.get(e.cardId) || []).filter((n) => n !== e.number);
      const duplicate = e.printings.length > 1;
      if (duplicate) stats.duplicates += 1;
      return {
        type: "card",
        number: e.number,
        cardId: e.cardId,
        rarities: [...new Set(e.printings.map((p) => p.rarity).filter(Boolean))],
        variants: [...new Set(e.printings.map((p) => p.variant))],
        printings: e.printings.length,
        duplicate,
        alsoNumbers: also,
      };
    };
    if (g.kind === "other" || g.entries.some((e) => !e.parsed)) {
      for (const e of g.entries) items.push(toCard(e));
      out.push({ prefix: g.prefix, kind: "other", items, present: g.entries.length, missing: 0 });
      continue;
    }
    // A number counts as present whatever its suffix: BS52-007(A) and (B) are the faces of number 7.
    const values = new Set(g.entries.map((e) => e.parsed.value));
    const lo = g.entries[0].parsed.value;
    const hi = g.entries[g.entries.length - 1].parsed.value;
    const leadingZero = g.entries.some((e) => e.parsed.digits.length > 1 && e.parsed.digits.startsWith("0"));
    const width = leadingZero ? Math.max(...g.entries.map((e) => e.parsed.digits.length)) : 0;
    const name = (v) => g.prefix + padded(v, width);
    const byValue = new Map();
    for (const e of g.entries) {
      if (!byValue.has(e.parsed.value)) byValue.set(e.parsed.value, []);
      byValue.get(e.parsed.value).push(e);
    }
    let missing = 0;
    for (let v = lo; v <= hi; v += 1) {
      if (values.has(v)) {
        for (const e of byValue.get(v)) items.push(toCard(e));
        continue;
      }
      let end = v;
      while (!values.has(end + 1)) end += 1; // hi is present, so this stops
      const prev = name(v - 1);
      const next = name(end + 1);
      if (g.kind === "main") {
        for (let k = v; k <= end; k += 1) items.push({ type: "gap", number: name(k), prev, next });
      } else {
        items.push({ type: "skip", from: name(v), to: name(end), count: end - v + 1, prev, next });
      }
      missing += end - v + 1;
      v = end;
    }
    if (g.kind === "main") stats.gaps += missing;
    else stats.skips += missing;
    out.push({ prefix: g.prefix, kind: g.kind, items, present: g.entries.length, missing });
  }
  const rank = { main: 0, skip: 1, other: 2 };
  out.sort((a, b) => rank[a.kind] - rank[b.kind] || collator.compare(a.prefix, b.prefix));
  return { groups: out, stats };
}

// ---------------------------------------------------------------- data

function loadPrintings(db, productId) {
  return rows(
    db,
    `SELECT n.number AS number, n.card_id AS cardId, r.code AS rarity, v.code AS variant
     FROM printings p
     JOIN card_numbers n ON n.id = p.card_number_id
     JOIN variants v ON v.id = p.variant_id
     LEFT JOIN rarities r ON r.id = p.rarity_id
     WHERE p.product_id = ?
     ORDER BY n.number`,
    [productId],
  );
}

function loadFindings(db, productId) {
  const byCard = new Map();
  for (const r of rows(
    db,
    `SELECT f.card_id AS cardId, f.rule_id AS ruleId, q.severity AS severity, q.title AS title
     FROM findings f JOIN quality_rules q ON q.id = f.rule_id
     WHERE f.card_id IN (SELECT n.card_id FROM printings p JOIN card_numbers n ON n.id = p.card_number_id WHERE p.product_id = ?)
     ORDER BY f.rule_id`,
    [productId],
  )) {
    if (!byCard.has(r.cardId)) byCard.set(r.cardId, new Map());
    byCard.get(r.cardId).set(r.ruleId, r);
  }
  return byCard;
}

// ---------------------------------------------------------------- rendering

const el = h("section", { id: "view-set", class: "view set-view", hidden: true });
let onlyIssues = false;

function tile(label, value, tone, title) {
  return h("div", { class: `stat${tone ? ` tone-${tone}` : ""}`, title }, h("dt", {}, label), h("dd", {}, fmt.format(value)));
}

function findingsCell(card, rules) {
  if (!card.findN) return null;
  const sev = SEVERITY_NAME[card.findTop];
  const word = { error: "Err", warning: "Warn", info: "Info" }[sev];
  const list = rules ? [...rules.values()] : [];
  const title = list.map((r) => `${r.ruleId} (${r.severity}): ${r.title}`).join("\n");
  return h(
    "span",
    { class: `find sev-${sev}`, title },
    h("span", { class: "sev-dot" }),
    `${word} ${card.findN}`,
    list.length ? h("span", { class: "rule-ids mono" }, list.map((r) => r.ruleId).join(", ")) : null,
  );
}

function colorDots(card) {
  return h(
    "span",
    { class: "dots", title: card.colors.join(" / ") || "no colour" },
    card.colors.length ? card.colors.map((c) => h("span", { class: `dot c-${c}` })) : h("span", { class: "muted" }, "–"),
    h("span", { class: "sr-only" }, card.colors.join(", ")),
  );
}

function cardRow(item, ctx, findings) {
  const card = ctx.catalog.byId.get(item.cardId);
  const checks = [];
  if (item.duplicate) {
    checks.push(
      h("span", { class: "dup-note", title: "More than one printing of this number in the product" }, `Duplicate number · ${item.printings} printings (${item.variants.join(", ")})`),
    );
  }
  const fcell = findingsCell(card, findings.get(item.cardId));
  if (fcell) checks.push(fcell);
  if (item.alsoNumbers.length) {
    checks.push(h("span", { class: "muted also", title: "The same card has several numbers in this product" }, `also ${item.alsoNumbers.join(", ")}`));
  }
  const issue = item.duplicate || card.findN > 0;
  return h(
    "tr",
    { class: `${item.duplicate ? "is-dup" : ""}${issue ? "" : " plain"}`.trim() },
    h("td", { class: "mono num-cell" }, item.number),
    h("td", { class: "name-cell" }, h("a", { href: `#/card/${card.id}`, class: card.nameEn ? "" : "missing" }, card.nameEn || "No English name")),
    h("td", {}, colorDots(card)),
    h("td", { class: "type-cell" }, card.typeName),
    h("td", { class: "num" }, String(card.cost)),
    h("td", { class: "rarity-cell" }, item.rarities.length ? item.rarities.map(rarityBadge) : h("span", { class: "muted" }, "–")),
    h("td", { class: "check-cell" }, checks.length ? h("div", { class: "checks" }, checks) : h("span", { class: "muted" }, "–")),
  );
}

function spanRow(className, ...children) {
  return h("tr", { class: className }, h("td", { colspan: 7 }, h("div", { class: "span-box" }, children)));
}

function renderGroup(group, ctx, findings) {
  const out = [];
  const hasIssue =
    (group.kind === "main" && group.missing > 0) ||
    group.items.some((i) => i.type === "card" && (i.duplicate || ctx.catalog.byId.get(i.cardId).findN > 0));
  const note =
    group.kind === "main"
      ? `${group.present} present${group.missing ? `, ${group.missing} missing` : ", no gaps"}`
      : group.kind === "skip"
        ? `${group.present} present · skips are expected in this scheme`
        : `${group.present} ${group.present === 1 ? "number" : "numbers"} · other set or no series, gaps not checked`;
  out.push(
    h(
      "tr",
      { class: `group-row${hasIssue ? "" : " plain"}` },
      h("th", { colspan: 7, scope: "colgroup" }, h("span", { class: "mono" }, group.prefix || "(no prefix)"), h("span", { class: "muted" }, note)),
    ),
  );
  for (const item of group.items) {
    if (item.type === "card") {
      out.push(cardRow(item, ctx, findings));
    } else if (item.type === "gap") {
      out.push(
        spanRow(
          "gap-row",
          h("span", { class: "mono num-cell" }, item.number),
          h("strong", {}, "Not in database"),
          h("span", { class: "muted" }, `missing between ${item.prev} and ${item.next}`),
        ),
      );
    } else {
      const range = item.count === 1 ? item.from : `${item.from} to ${item.to}`;
      out.push(
        spanRow(
          "skip-row plain",
          h("span", { class: "mono num-cell" }, range),
          h("span", {}, "Expected skip"),
          h("span", { class: "muted" }, `not in database, between ${item.prev} and ${item.next}`),
        ),
      );
    }
  }
  return out;
}

function render(route, ctx) {
  const product = ctx.catalog.productsById.get(route.id);
  clear(el);
  const back = h("a", { class: "back", href: browseHash() }, "← Back to the list");
  if (!product) {
    el.append(back, h("div", { class: "placeholder" }, h("h1", {}, `Set ${route.id} not found`), h("p", { class: "muted" }, "There is no product with this id in the database.")));
    return;
  }
  const type = rows(ctx.db, "SELECT name, code FROM product_types WHERE id = ?", [product.typeId])[0];
  const printings = loadPrintings(ctx.db, product.id);
  const findings = loadFindings(ctx.db, product.id);
  const { groups, stats } = analyse(printings, product, type.code);

  const withFindings = new Set();
  for (const p of printings) if (ctx.catalog.byId.get(p.cardId).findN > 0) withFindings.add(p.cardId);

  const checked = groups.some((g) => g.kind !== "other");
  const toggle = h("input", { type: "checkbox", id: "set-only" });
  toggle.checked = onlyIssues;
  const table = h("table", { class: `set-table${onlyIssues ? " only-issues" : ""}` });
  toggle.addEventListener("change", () => {
    onlyIssues = toggle.checked;
    table.classList.toggle("only-issues", onlyIssues);
  });

  table.append(
    h(
      "thead",
      {},
      h("tr", {}, ...["Number", "Name", "Colour", "Type", "Cost", "Rarity", "Check"].map((label, i) => h("th", { scope: "col", class: i === 4 ? "num" : "" }, label))),
    ),
    h("tbody", {}, groups.flatMap((g) => renderGroup(g, ctx, findings))),
  );

  const gapHint = checked
    ? stats.skips
      ? `${fmt.format(stats.skips)} more numbers are skipped in X, CP, RV and similar schemes: that is expected, so they are not counted as gaps`
      : "Gaps are counted in the main series of the set; X, CP, RV and similar schemes may skip numbers"
    : "Gaps are not checked for this product: its numbers are not one continuous series";
  el.append(
    back,
    h(
      "div",
      { class: "set-head" },
      h(
        "div",
        { class: "set-title" },
        h("span", { class: "mono muted" }, product.code || "No product code"),
        h("h1", {}, product.name),
        h("span", { class: "muted" }, `${type.name} · released ${product.release_date || "date unknown"}`),
        h("a", { href: `#/?set=${product.id}` }, "Browse these cards in the list →"),
      ),
      h(
        "dl",
        { class: "stats" },
        tile("Numbers present", stats.numbers, "", "Distinct card numbers printed in this product"),
        tile("Gaps", stats.gaps, stats.gaps ? "err" : "", "Missing numbers between the lowest and the highest of the main series"),
        tile("Duplicates", stats.duplicates, stats.duplicates ? "warn" : "", "Numbers with more than one printing in this product"),
        tile("With findings", withFindings.size, withFindings.size ? "info" : "", "Cards of this set that have at least one quality finding"),
      ),
    ),
    h(
      "div",
      { class: "set-tools" },
      h("label", { class: "check", for: "set-only" }, toggle, h("span", {}, "Only gaps, duplicates and findings")),
      h("span", { class: "spacer" }),
      h("span", { class: "legend" }, h("span", { class: "key key-gap" }), "Gap"),
      h("span", { class: "legend" }, h("span", { class: "key key-dup" }), "Duplicate number"),
      h("span", { class: "legend" }, h("span", { class: "key key-skip" }), "Expected skip"),
    ),
    h("p", { class: "muted set-hint" }, `${gapHint}.`),
    printings.length
      ? h("div", { class: "set-scroll" }, table)
      : h("div", { class: "placeholder" }, h("h1", {}, "No cards in this set"), h("p", { class: "muted" }, "No printing refers to this product.")),
  );
  window.scrollTo(0, 0);
}

export function initSetView(ctx) {
  document.getElementById("main").append(el);
  register("set", { el, show: (route, context) => render(route, context ?? ctx) });
}
