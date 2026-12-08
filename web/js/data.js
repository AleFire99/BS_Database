// Loads the card catalog into plain JS objects once, so filtering and sorting
// never touch SQL. Search is the only per-keystroke query (search.js).
import { rows } from "./db.js";

const SEVERITY_RANK = { error: 1, warning: 2, info: 3 };
export const SEVERITY_NAME = { 1: "error", 2: "warning", 3: "info" };

export function loadCatalog(db) {
  const t0 = performance.now();

  const types = rows(db, "SELECT id, code, name FROM card_types ORDER BY id");
  const colors = rows(db, "SELECT id, code, name FROM colors ORDER BY id");
  const products = rows(
    db,
    `SELECT id, code, ifnull(nullif(name_en, ''), name_jp) AS name, release_date, product_type_id AS typeId
     FROM products ORDER BY release_date DESC, code`,
  );
  const families = rows(
    db,
    "SELECT id, ifnull(nullif(name_en, ''), ifnull(code, 'Family ' || id)) AS name FROM families ORDER BY name COLLATE NOCASE",
  );
  // 722 products have no code (promos, magazines...): the label falls back to the English name.
  for (const p of products) p.label = p.code || p.name;
  const productsById = new Map(products.map((p) => [p.id, p]));
  const productOrder = new Map(products.map((p, i) => [p.id, i]));
  const typesById = new Map(types.map((t) => [t.id, t]));

  const cards = [];
  const byId = new Map();
  for (const r of rows(
    db,
    `SELECT c.id, c.cost, c.card_type_id AS typeId, c.name_en AS nameEn,
            s.code AS status, src.code AS source
     FROM cards c
     JOIN translation_statuses s ON s.id = c.en_status_id
     LEFT JOIN translation_sources src ON src.id = c.en_source_id`,
  )) {
    const type = typesById.get(r.typeId);
    const card = {
      id: r.id,
      num: "",
      numCount: 0,
      nameEn: (r.nameEn || "").trim(),
      cost: r.cost,
      typeId: r.typeId,
      typeCode: type.code,
      typeName: type.name,
      colors: [],
      products: [],
      setLabel: "",
      families: [],
      findN: 0,
      findTop: 0,
      status: r.status,
      source: r.source,
      machine: r.status === "machine",
      missingEn: !(r.nameEn || "").trim(),
      missingImage: true,
      legal: { standard: false, eternal: false },
      maxCopies: null,
      defaultCopies: 3,
      banned: false,
      mark: null,
      regSource: null,
      regAsOf: null,
    };
    cards.push(card);
    byId.set(card.id, card);
  }

  for (const r of rows(db, "SELECT card_id AS id, number FROM card_numbers ORDER BY number")) {
    const card = byId.get(r.id);
    if (!card.num) card.num = r.number;
    card.numCount += 1;
  }
  for (const r of rows(db, "SELECT cc.card_id AS id, c.code FROM card_colors cc JOIN colors c ON c.id = cc.color_id ORDER BY c.id")) {
    byId.get(r.id).colors.push(r.code);
  }
  for (const r of rows(
    db,
    `SELECT DISTINCT n.card_id AS id, p.product_id AS pid
     FROM printings p JOIN card_numbers n ON n.id = p.card_number_id`,
  )) {
    byId.get(r.id).products.push(r.pid);
  }
  for (const card of cards) {
    // The "set" column shows the earliest product the card was printed in.
    let best = null;
    for (const pid of card.products) {
      if (best === null || productOrder.get(pid) > productOrder.get(best)) best = pid;
    }
    card.setLabel = best === null ? "" : productsById.get(best).label;
    card.setId = best;
  }
  for (const r of rows(db, "SELECT card_id AS id, family_id AS fid FROM card_families")) {
    byId.get(r.id).families.push(r.fid);
  }
  for (const r of rows(
    db,
    `SELECT f.card_id AS id, count(*) AS n, group_concat(DISTINCT q.severity) AS sev
     FROM findings f JOIN quality_rules q ON q.id = f.rule_id
     WHERE f.card_id IS NOT NULL GROUP BY f.card_id`,
  )) {
    const card = byId.get(r.id);
    card.findN = r.n;
    card.findTop = Math.min(...r.sev.split(",").map((s) => SEVERITY_RANK[s]));
  }
  for (const r of rows(
    db,
    `SELECT e.card_id AS id, max(s.code = 'machine') AS machine,
            max(e.text_en IS NULL OR trim(e.text_en) = '') AS missing
     FROM card_effects e JOIN translation_statuses s ON s.id = e.en_status_id
     GROUP BY e.card_id`,
  )) {
    const card = byId.get(r.id);
    if (r.machine) card.machine = true;
    if (r.missing) card.missingEn = true;
  }
  for (const r of rows(
    db,
    `SELECT DISTINCT n.card_id AS id FROM printing_images i
     JOIN printings p ON p.id = i.printing_id JOIN card_numbers n ON n.id = p.card_number_id`,
  )) {
    byId.get(r.id).missingImage = false;
  }

  loadLegality(db, byId);

  return {
    cards,
    byId,
    types,
    colors,
    products,
    productsById,
    families,
    total: cards.length,
    loadMs: performance.now() - t0,
  };
}

/**
 * Legality, read once (ADR 0017): the view card_format_legality pivoted per card, and the
 * regulation sources of each deck-name key. mark is "banned", "limited" (fewer or more
 * copies than the format default), "unlimited" (max_copies NULL) or null.
 */
function loadLegality(db, byId) {
  const defaults = new Map(rows(db, "SELECT f.code, d.default_copies AS n FROM deck_rules d JOIN formats f ON f.id = d.format_id").map((r) => [r.code, r.n]));
  for (const r of rows(db, "SELECT card_id AS id, format_code AS code, legal, max_copies AS max FROM card_format_legality")) {
    const card = byId.get(r.id);
    card.legal[r.code] = r.legal === 1;
    if (r.code === "eternal") {
      card.maxCopies = r.max;
      card.defaultCopies = defaults.get("eternal") ?? 3;
    }
  }
  for (const card of byId.values()) {
    if (!card.legal.eternal) card.mark = "banned";
    else if (card.maxCopies === null) card.mark = "unlimited";
    else if (card.maxCopies !== card.defaultCopies) card.mark = "limited";
    card.banned = card.mark === "banned";
  }
  for (const r of rows(
    db,
    `SELECT c.id, max(r.source = 'type_mark') AS mark, max(r.as_of) AS asOf
     FROM cards c JOIN card_regulations r ON r.deck_name_key = c.deck_name_key
     GROUP BY c.id`,
  )) {
    const card = byId.get(r.id);
    card.regSource = r.mark ? "type_mark" : "card_text";
    card.regAsOf = r.asOf;
  }
}
