// Thumbnails (ADR 0013, decision 6). The grid shows placeholders unless the user
// opts in AND the kill switch in config.js is on. Images are hotlinked from
// printing_images.source_url, never stored or proxied.
import { IMAGES_ENABLED } from "./config.js";

const KEY = "corecheck.thumbnails";
let stmt = null;
const cache = new Map();

export function imagesAllowed() {
  return IMAGES_ENABLED;
}

export function thumbnailsOn() {
  if (!IMAGES_ENABLED) return false;
  try {
    return localStorage.getItem(KEY) === "1";
  } catch (e) {
    return false;
  }
}

export function setThumbnails(on) {
  try {
    localStorage.setItem(KEY, on ? "1" : "0");
  } catch (e) {
    // Blocked storage: the opt-in lasts for this page view only (state in browse.js).
  }
}

/** The small image of a card (first printing that has one), or null. */
export function smallImageUrl(db, cardId) {
  if (!IMAGES_ENABLED) return null;
  if (cache.has(cardId)) return cache.get(cardId);
  stmt ||= db.prepare(
    `SELECT i.source_url FROM printing_images i
     JOIN image_sizes s ON s.id = i.image_size_id
     JOIN printings p ON p.id = i.printing_id
     JOIN card_numbers n ON n.id = p.card_number_id
     WHERE n.card_id = ? AND s.code = 'small'
     ORDER BY i.position, p.id LIMIT 1`,
  );
  stmt.bind([cardId]);
  const url = stmt.step() ? stmt.get()[0] : null;
  stmt.reset();
  cache.set(cardId, url);
  return url;
}
