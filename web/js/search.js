// Substring search over an in-memory table, one row per card.
//
// sql.js 1.17.0 has no FTS5 (ADR 0013, decision 5), so the page keeps one
// searchable text per card (names jp+en, all numbers, effects jp+en) and runs
// LIKE on it. LIKE is case-insensitive for ASCII; Japanese matches as is.

const BUILD_SQL = `
CREATE TABLE search_text AS
SELECT c.id AS card_id,
       c.name_jp || ' ' || ifnull(c.name_en, '') || ' '
       || ifnull((SELECT group_concat(n.number, ' ') FROM card_numbers n WHERE n.card_id = c.id), '') || ' '
       || ifnull((SELECT group_concat(e.text_jp || ' ' || ifnull(e.text_en, ''), ' ')
                  FROM card_effects e WHERE e.card_id = c.id), '') AS txt
FROM cards c`;

/** Builds the table. Returns the build time in milliseconds. */
export function buildSearchIndex(db) {
  const t0 = performance.now();
  db.run(BUILD_SQL);
  return performance.now() - t0;
}

function escapeLike(word) {
  return word.replace(/[\\%_]/g, (ch) => `\\${ch}`);
}

/** Words are ANDed, so "phoenix knight" needs both. Returns null for no query. */
export function parseQuery(q) {
  const words = q.trim().split(/\s+/).filter(Boolean).slice(0, 8);
  return words.length ? words : null;
}

/** Set of matching card ids, or null when the query is empty. */
export function search(db, q) {
  const words = parseQuery(q);
  if (!words) return null;
  const where = words.map(() => "txt LIKE ? ESCAPE '\\'").join(" AND ");
  const stmt = db.prepare(`SELECT card_id FROM search_text WHERE ${where}`);
  try {
    stmt.bind(words.map((w) => `%${escapeLike(w)}%`));
    const ids = new Set();
    while (stmt.step()) ids.add(stmt.get()[0]);
    return ids;
  } finally {
    stmt.free();
  }
}
