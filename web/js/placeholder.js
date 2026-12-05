// Placeholder for the card and set views until #186 (detail) and #187 (set view)
// register their own. Replace by registering "card" / "set" from a new file.
import { browseHash, register } from "./router.js";
import { clear, h } from "./dom.js";

function makePlaceholder(name, issue, describe) {
  const el = document.getElementById("view-detail");
  register(name, {
    el,
    show(route, ctx) {
      clear(el).append(
        h("a", { class: "back", href: browseHash() }, "← Back to the list"),
        h("div", { class: "placeholder" },
          h("h1", {}, describe(route, ctx)),
          h("p", { class: "muted" }, `This view is built in issue #${issue}. The route #/${name}/${route.id} is already wired.`),
        ),
      );
    },
  });
}

export function registerPlaceholders() {
  makePlaceholder("card", 186, (route, ctx) => {
    const card = ctx.catalog.byId.get(route.id);
    return card ? `${card.num}: ${card.nameEn || "No English name"}` : `Card ${route.id}`;
  });
  makePlaceholder("set", 187, (route, ctx) => {
    const set = ctx.catalog.productsById.get(route.id);
    return set ? `${set.code || "Set"}: ${set.name}` : `Set ${route.id}`;
  });
}
