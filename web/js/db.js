// Fetch, decompress and open the database with sql.js (ADR 0013).
import { DB_SIZE_HINT, DB_URL, EXPECTED_SCHEMA } from "./config.js";

/** kind: "unsupported" | "fetch" | "decompress" | "open" | "schema" */
export class LoadError extends Error {
  constructor(kind, message, detail = "") {
    super(message);
    this.kind = kind;
    this.detail = detail;
  }
}

export function checkSupport() {
  if (typeof WebAssembly !== "object") {
    throw new LoadError("unsupported", "This browser has no WebAssembly support, which the page needs to read the database.");
  }
  if (typeof DecompressionStream !== "function") {
    throw new LoadError("unsupported", "This browser has no DecompressionStream support. Use a current Chrome, Edge, Firefox or Safari.");
  }
  if (typeof globalThis.initSqlJs !== "function") {
    throw new LoadError("open", "The bundled sql.js did not load (web/vendor/sql.js/sql-wasm.js).");
  }
}

async function download(url, onProgress) {
  let response;
  try {
    response = await fetch(url, { cache: "no-cache" });
  } catch (err) {
    throw new LoadError("fetch", "The database could not be downloaded. Check your connection and retry.", String(err));
  }
  if (!response.ok) {
    throw new LoadError(
      "fetch",
      `The database could not be downloaded (HTTP ${response.status}).`,
      `${response.url}\nSee web/README.md for how to place the file.`,
    );
  }
  const header = Number(response.headers.get("Content-Length"));
  const total = header > 0 ? header : DB_SIZE_HINT;
  const chunks = [];
  let loaded = 0;
  const reader = response.body.getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    loaded += value.length;
    onProgress({ loaded, total: Math.max(total, loaded), exact: header > 0 });
  }
  return concat(chunks, loaded);
}

function concat(chunks, size) {
  const out = new Uint8Array(size);
  let at = 0;
  for (const chunk of chunks) {
    out.set(chunk, at);
    at += chunk.length;
  }
  return out;
}

async function gunzip(bytes) {
  // Some servers decompress for us; a SQLite file starts with "SQLite format 3".
  if (!(bytes[0] === 0x1f && bytes[1] === 0x8b)) return bytes;
  try {
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  } catch (err) {
    throw new LoadError("decompress", "The database file is damaged (gzip failed).", String(err));
  }
}

function readMeta(db) {
  let res;
  try {
    res = db.exec("SELECT schema_version, data_version, built_at FROM schema_meta WHERE id = 1");
  } catch (err) {
    throw new LoadError("schema", "This file is not a Battle Spirits database built by bsdb (no schema_meta table).", String(err));
  }
  if (!res.length) throw new LoadError("schema", "The database has no schema_meta row.");
  const [schemaVersion, dataVersion, builtAt] = res[0].values[0];
  if (!String(schemaVersion).startsWith(`${EXPECTED_SCHEMA}.`)) {
    throw new LoadError(
      "schema",
      `This page reads schema ${EXPECTED_SCHEMA}.x, but the database is schema ${schemaVersion}.`,
      "Use a page and a database from the same release. The page refuses other versions (ADR 0013).",
    );
  }
  return { schemaVersion, dataVersion, builtAt };
}

/** Returns {db, meta, timings}. timings are milliseconds. */
export async function loadDatabase(onProgress) {
  checkSupport();
  const t0 = performance.now();
  const compressed = await download(DB_URL, onProgress);
  const t1 = performance.now();
  const bytes = await gunzip(compressed);
  const t2 = performance.now();
  let db;
  try {
    const SQL = await globalThis.initSqlJs({ locateFile: (file) => `vendor/sql.js/${file}` });
    db = new SQL.Database(bytes);
  } catch (err) {
    throw new LoadError("open", "The database could not be opened.", String(err));
  }
  const meta = readMeta(db);
  const t3 = performance.now();
  return {
    db,
    meta,
    timings: { download: t1 - t0, decompress: t2 - t1, open: t3 - t2 },
    sizes: { compressed: compressed.length, raw: bytes.length },
  };
}

/** Run a query, return an array of row objects. */
export function rows(db, sql, params = []) {
  const stmt = db.prepare(sql);
  try {
    stmt.bind(params);
    const out = [];
    while (stmt.step()) out.push(stmt.getAsObject());
    return out;
  } finally {
    stmt.free();
  }
}
