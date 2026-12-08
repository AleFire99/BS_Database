// Queries for the card detail view (#186). Everything is read on demand for one
// card; the catalog holds no Japanese text. A card can have several numbers and a
// number several printings (ADR 0004), so nothing here assumes one of either.
import { rows } from "./db.js";

const ONE = (db, sql, params) => rows(db, sql, params)[0] || null;

export function loadCard(db, id) {
  const card = ONE(
    db,
    `SELECT c.*, t.code AS type_code, t.name AS type_name,
            ns.code AS name_status, nsrc.code AS name_source,
            fs.code AS flavor_status, fsrc.code AS flavor_source
     FROM cards c
     JOIN card_types t ON t.id = c.card_type_id
     JOIN translation_statuses ns ON ns.id = c.en_status_id
     LEFT JOIN translation_sources nsrc ON nsrc.id = c.en_source_id
     JOIN translation_statuses fs ON fs.id = c.flavor_en_status_id
     LEFT JOIN translation_sources fsrc ON fsrc.id = c.flavor_en_source_id
     WHERE c.id = ?`,
    [id],
  );
  if (!card) return null;

  const numbers = rows(db, "SELECT id, number FROM card_numbers WHERE card_id = ? ORDER BY number", [id]);
  // The other face of a flip card, per number (ADR 0014): the (A) number points to its (B) and back.
  for (const n of numbers) {
    n.otherFace = ONE(
      db,
      `SELECT o.number, o.card_id AS cardId, oc.name_en AS nameEn, oc.name_jp AS nameJp
       FROM card_faces f
       JOIN card_numbers o ON o.id = CASE WHEN f.front_number_id = ?1 THEN f.back_number_id ELSE f.front_number_id END
       JOIN cards oc ON oc.id = o.card_id
       WHERE f.front_number_id = ?1 OR f.back_number_id = ?1`,
      [n.id],
    );
  }
  const printings = rows(
    db,
    `SELECT p.id, p.card_number_id AS numberId, n.number, p.product_id AS productId,
            pr.code AS productCode, pr.name_en AS productName, pr.name_jp AS productNameJp, pr.release_date AS released,
            v.code AS variantCode, v.name AS variant, r.code AS rarity, p.block_icon AS blockIcon, p.illustrator,
            p.detail_jp AS detailJp, p.note_jp AS noteJp
     FROM printings p
     JOIN card_numbers n ON n.id = p.card_number_id
     JOIN products pr ON pr.id = p.product_id
     JOIN variants v ON v.id = p.variant_id
     LEFT JOIN rarities r ON r.id = p.rarity_id
     WHERE n.card_id = ?
     ORDER BY n.number, pr.release_date, pr.code, p.id`,
    [id],
  );
  const images = new Map();
  for (const r of rows(
    db,
    `SELECT i.printing_id AS pid, s.code AS size, i.source_url AS url
     FROM printing_images i
     JOIN image_sizes s ON s.id = i.image_size_id
     JOIN printings p ON p.id = i.printing_id
     JOIN card_numbers n ON n.id = p.card_number_id
     WHERE n.card_id = ? ORDER BY i.position`,
    [id],
  )) {
    const entry = images.get(r.pid) || {};
    entry[r.size] ||= r.url;
    images.set(r.pid, entry);
  }
  for (const p of printings) p.image = images.get(p.id) || null;

  const levels = rows(
    db,
    "SELECT id, level, cores, battle_points AS bp, count_condition_jp AS conditionJp, note_jp AS noteJp FROM card_levels WHERE card_id = ? ORDER BY level",
    [id],
  );
  const levelOf = new Map(levels.map((l) => [l.id, l.level]));

  const effects = rows(
    db,
    `SELECT e.id, e.position, k.code AS kind, k.name AS kindName, e.timing_jp AS timingJp, e.timing_en AS timingEn,
            e.text_jp AS textJp, e.text_en AS textEn, s.code AS status, src.code AS source
     FROM card_effects e
     JOIN effect_kinds k ON k.id = e.effect_kind_id
     JOIN translation_statuses s ON s.id = e.en_status_id
     LEFT JOIN translation_sources src ON src.id = e.en_source_id
     WHERE e.card_id = ? ORDER BY e.position`,
    [id],
  );
  for (const e of effects) {
    e.levels = rows(db, "SELECT card_level_id AS lid FROM card_effect_levels WHERE card_effect_id = ?", [e.id])
      .map((r) => levelOf.get(r.lid))
      .filter((n) => n != null)
      .sort((a, b) => a - b);
    e.keywords = rows(
      db,
      `SELECT k.code, k.name, ek.parameter_jp AS parameterJp FROM card_effect_keywords ek
       JOIN keywords k ON k.id = ek.keyword_id WHERE ek.card_effect_id = ? ORDER BY k.name`,
      [e.id],
    );
  }

  const detailRow = (table, cols) =>
    ONE(
      db,
      `SELECT ${cols}, s.code AS status, src.code AS source FROM ${table} d
       JOIN translation_statuses s ON s.id = d.en_status_id
       LEFT JOIN translation_sources src ON src.id = d.en_source_id WHERE d.card_id = ?`,
      [id],
    );

  return {
    card,
    numbers,
    printings,
    levels,
    effects,
    colors: rows(db, "SELECT c.code, c.name FROM card_colors cc JOIN colors c ON c.id = cc.color_id WHERE cc.card_id = ? ORDER BY c.id", [id]),
    symbols: rows(
      db,
      `SELECT s.code, s.name, cs.count, cs.variant_jp AS variantJp, cs.color_jp AS colorJp
       FROM card_symbols cs JOIN symbols s ON s.id = cs.symbol_id WHERE cs.card_id = ? ORDER BY s.id`,
      [id],
    ),
    reductions: rows(
      db,
      "SELECT s.code, s.name, r.count FROM card_reductions r JOIN symbols s ON s.id = r.symbol_id WHERE r.card_id = ? ORDER BY s.id",
      [id],
    ),
    families: rows(
      db,
      `SELECT f.id, f.code, f.name_jp AS nameJp, f.name_en AS nameEn, s.code AS status, src.code AS source
       FROM card_families cf JOIN families f ON f.id = cf.family_id
       JOIN translation_statuses s ON s.id = f.en_status_id
       LEFT JOIN translation_sources src ON src.id = f.en_source_id
       WHERE cf.card_id = ? ORDER BY f.name_jp`,
      [id],
    ),
    brave: detailRow("brave_details", "d.fusion_condition_jp AS conditionJp, d.fusion_condition_en AS conditionEn, d.fusion_bp_bonus AS bpBonus"),
    ultimate: detailRow("ultimate_details", "d.summon_condition_jp AS conditionJp, d.summon_condition_en AS conditionEn"),
    credits: rows(db, "SELECT role_jp AS roleJp, name, note FROM card_credits WHERE card_id = ? ORDER BY position", [id]),
    pages: rows(
      db,
      `SELECT sp.url, sp.fetched_at AS fetchedAt, sp.parser_version AS parser, s.code AS source
       FROM card_source_pages cs JOIN source_pages sp ON sp.id = cs.source_page_id
       JOIN sources s ON s.id = sp.source_id WHERE cs.card_id = ? ORDER BY sp.url`,
      [id],
    ),
    findings: rows(
      db,
      `SELECT f.id, f.rule_id AS rule, f.entity_kind AS entityKind, f.entity_id AS entityId, f.example, q.severity, q.title
       FROM findings f JOIN quality_rules q ON q.id = f.rule_id
       WHERE f.card_id = ? ORDER BY CASE q.severity WHEN 'error' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END, f.rule_id, f.id`,
      [id],
    ),
  };
}
