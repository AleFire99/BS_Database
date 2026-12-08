// Browse state: parsing it from and writing it to the URL hash, applying the
// filters and sorting. All filters combine with AND, and with the search.

export const REVIEW_FLAGS = [
  { key: "findings", label: "Has findings", test: (c) => c.findN > 0 },
  { key: "machine", label: "Machine-translated", test: (c) => c.machine },
  { key: "noimage", label: "Missing image", test: (c) => c.missingImage },
  { key: "noen", label: "Missing English", test: (c) => c.missingEn },
];

export const FORMAT_FILTERS = [
  { key: "standard", label: "Standard-legal", test: (c) => c.legal.standard },
  { key: "eternal", label: "Eternal-legal", test: (c) => c.legal.eternal },
  { key: "restricted", label: "Banned or limited", test: (c) => c.mark === "banned" || c.mark === "limited" },
];

export const SORTS = [
  { key: "number", label: "Number" },
  { key: "name", label: "Name" },
  { key: "type", label: "Type" },
  { key: "cost", label: "Cost" },
  { key: "set", label: "Set" },
  { key: "findings", label: "Findings" },
];

export const COST_MAX_EXACT = 9; // "10+" covers the rest

export function defaultState() {
  return { q: "", colors: [], cost: "", type: "", set: "", family: "", format: "", flags: [], view: "table", sort: "number", dir: "asc" };
}

const list = (value) => (value ? value.split(",").filter(Boolean) : []);

export function parseState(query) {
  const s = defaultState();
  s.q = query.get("q") || "";
  s.colors = list(query.get("color")).sort();
  s.cost = /^\d+\+?$/.test(query.get("cost") || "") ? query.get("cost") : "";
  s.type = query.get("type") || "";
  s.set = /^\d+$/.test(query.get("set") || "") ? query.get("set") : "";
  s.family = /^\d+$/.test(query.get("family") || "") ? query.get("family") : "";
  s.format = FORMAT_FILTERS.some((f) => f.key === query.get("format")) ? query.get("format") : "";
  s.flags = list(query.get("review")).filter((f) => REVIEW_FLAGS.some((r) => r.key === f)).sort();
  s.view = query.get("view") === "grid" ? "grid" : "table";
  s.sort = SORTS.some((x) => x.key === query.get("sort")) ? query.get("sort") : "number";
  s.dir = query.get("dir") === "desc" ? "desc" : "asc";
  return s;
}

export function serializeState(s) {
  const d = defaultState();
  const p = new URLSearchParams();
  if (s.q) p.set("q", s.q);
  if (s.colors.length) p.set("color", [...s.colors].sort().join(","));
  for (const [param, key] of [["cost", "cost"], ["type", "type"], ["set", "set"], ["family", "family"], ["format", "format"]]) {
    if (s[key] !== d[key]) p.set(param, s[key]);
  }
  if (s.flags.length) p.set("review", [...s.flags].sort().join(","));
  if (s.view !== d.view) p.set("view", s.view);
  if (s.sort !== d.sort) p.set("sort", s.sort);
  if (s.dir !== d.dir) p.set("dir", s.dir);
  const text = p.toString();
  return text ? `#/?${text}` : "#/";
}

/** Names of the active filters (the search text is not a filter). */
export function activeFilters(s) {
  const out = [];
  for (const c of s.colors) out.push({ key: "color", value: c });
  for (const k of ["cost", "type", "set", "family", "format"]) if (s[k]) out.push({ key: k, value: s[k] });
  for (const f of s.flags) out.push({ key: "flag", value: f });
  return out;
}

export function withoutFilter(s, filter) {
  const next = { ...s, colors: [...s.colors], flags: [...s.flags] };
  if (filter.key === "color") next.colors = next.colors.filter((c) => c !== filter.value);
  else if (filter.key === "flag") next.flags = next.flags.filter((f) => f !== filter.value);
  else next[filter.key] = "";
  return next;
}

export function clearFilters(s) {
  return { ...s, colors: [], cost: "", type: "", set: "", family: "", format: "", flags: [] };
}

function costTest(value) {
  if (!value) return null;
  if (value.endsWith("+")) {
    const min = Number(value.slice(0, -1));
    return (c) => c.cost >= min;
  }
  const exact = Number(value);
  return (c) => c.cost === exact;
}

/** searchIds: Set of card ids from search.js, or null for no query. */
export function applyFilters(catalog, s, searchIds) {
  const tests = [];
  if (searchIds) tests.push((c) => searchIds.has(c.id));
  if (s.colors.length) tests.push((c) => c.colors.some((x) => s.colors.includes(x)));
  const cost = costTest(s.cost);
  if (cost) tests.push(cost);
  if (s.type) tests.push((c) => c.typeCode === s.type);
  if (s.set) {
    const id = Number(s.set);
    tests.push((c) => c.products.includes(id));
  }
  if (s.family) {
    const id = Number(s.family);
    tests.push((c) => c.families.includes(id));
  }
  if (s.format) tests.push(FORMAT_FILTERS.find((f) => f.key === s.format).test);
  for (const key of s.flags) tests.push(REVIEW_FLAGS.find((f) => f.key === key).test);
  const out = tests.length ? catalog.cards.filter((c) => tests.every((t) => t(c))) : catalog.cards.slice();
  return sortCards(out, s);
}

const collator = new Intl.Collator("en", { numeric: true, sensitivity: "base" });

const COMPARE = {
  number: (a, b) => (a.num < b.num ? -1 : a.num > b.num ? 1 : 0),
  name: (a, b) => collator.compare(a.nameEn || "￿", b.nameEn || "￿"),
  type: (a, b) => collator.compare(a.typeName, b.typeName),
  cost: (a, b) => a.cost - b.cost,
  set: (a, b) => collator.compare(a.setLabel || "￿", b.setLabel || "￿"),
  findings: (a, b) => a.findN - b.findN,
};

export function sortCards(cards, s) {
  const cmp = COMPARE[s.sort];
  const sign = s.dir === "desc" ? -1 : 1;
  return cards.sort((a, b) => sign * cmp(a, b) || COMPARE.number(a, b));
}
