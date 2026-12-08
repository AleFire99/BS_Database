// Hash router. Views register themselves; #186 and #187 add files, not edits here.
//
//   #/                      browse (filters in the query part: #/?q=...&color=red)
//   #/card/<card_id>        card detail   (view "card")
//   #/set/<product_id>      set view      (view "set")
//   #/decks                 deck list     (view "decks")
//   #/deck/<deck_id>        deck editor   (view "deck"; the id is a string)
//
// A view is {el: HTMLElement, show(route, ctx), hide()}.

const views = new Map();
let ctx = null;
let active = null;
let lastBrowseHash = "#/";

export function register(name, view) {
  views.set(name, view);
}

export function getView(name) {
  return views.get(name);
}

export function setContext(value) {
  ctx = value;
}

export function parseRoute(hash = location.hash) {
  const [path, query = ""] = hash.replace(/^#/, "").split("?");
  const m = /^\/(card|set)\/(\d+)\/?$/.exec(path);
  if (m) return { name: m[1], id: Number(m[2]), query: new URLSearchParams(query) };
  if (path.replace(/\/$/, "") === "/decks") return { name: "decks", id: null, query: new URLSearchParams(query) };
  const d = /^\/deck\/([\w-]+)\/?$/.exec(path);
  if (d) return { name: "deck", id: d[1], query: new URLSearchParams(query) };
  return { name: "browse", id: null, query: new URLSearchParams(query) };
}

/** The hash to return to from a detail view, with the filters intact. */
export function browseHash() {
  return lastBrowseHash;
}

export function go(hash) {
  if (location.hash === hash) dispatch();
  else location.hash = hash;
}

export function dispatch() {
  if (!ctx) return;
  const route = parseRoute();
  if (route.name === "browse") lastBrowseHash = location.hash || "#/";
  const next = views.get(route.name) || views.get("browse");
  if (active && active !== next) {
    active.hide?.();
    active.el.hidden = true;
  }
  active = next;
  next.el.hidden = false;
  next.show(route, ctx);
}

export function start() {
  window.addEventListener("hashchange", dispatch);
  dispatch();
}

export function hideAll() {
  active?.hide?.();
  for (const view of views.values()) view.el.hidden = true;
  active = null;
}
