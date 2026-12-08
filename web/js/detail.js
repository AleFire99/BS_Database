// Card detail view (#186). Registered as "card" (#/card/<card_id>). On a wide screen it
// is a panel at the right with the list still visible; on a narrow one it takes the page.
// Japanese text is rendered but hidden until "Show original" is on (CSS class on the root).
import { actions } from "./browse.js";
import { IMAGES_ENABLED } from "./config.js";
import { addButton, addToActive } from "./deckapp.js";
import { loadCard } from "./detail-data.js";
import { clear, h, legalityBadges, rarityBadge } from "./dom.js";
import { openReport } from "./report.js";
import { browseHash, getView, parseRoute, register } from "./router.js";

const WIDE = "(min-width: 1100px)";
const ORIGINAL_KEY = "corecheck.original";
const STATUS_LABEL = { pending: "Pending", machine: "Machine", reviewed: "Reviewed", failed: "Failed" };
const SEVERITY_LABEL = { error: "Errors", warning: "Warnings", info: "Info" };

function storedOriginal() {
  try {
    return localStorage.getItem(ORIGINAL_KEY) === "1";
  } catch (e) {
    return false;
  }
}

function storeOriginal(on) {
  try {
    localStorage.setItem(ORIGINAL_KEY, on ? "1" : "0");
  } catch (e) {
    // Blocked storage: the toggle lasts for this page view only.
  }
}

// ---------------------------------------------------------------- small pieces

/** Translation badges: the status code, then the source code (ADR 0005, ADR 0012). */
function badges(status, source) {
  return h(
    "span",
    { class: "badges" },
    h("span", { class: `badge st-${status}`, title: `Translation status: ${status}` }, STATUS_LABEL[status] || status),
    source ? h("span", { class: "badge src", title: `Translation source: ${source}` }, source) : null,
  );
}

const jp = (text, extra = "") => h("span", { class: `jp ${extra}`.trim(), lang: "ja" }, h("span", { class: "lang-tag" }, "JA"), text);

function row(label, ...value) {
  return [h("dt", {}, label), h("dd", {}, ...value)];
}

function group(title, ...children) {
  return h("section", { class: "grp" }, h("h3", {}, title), ...children);
}

function colorDots(colors) {
  return h(
    "span",
    { class: "dots" },
    colors.length ? colors.map((c) => h("span", { class: `dot c-${c.code}`, title: c.name })) : null,
    colors.length ? colors.map((c) => c.name).join(", ") : "No colour",
  );
}

function levelSpan(levels) {
  if (!levels.length) return "";
  return levels.length === 1 ? `Lv ${levels[0]}` : `Lv ${levels.join(", ")}`;
}

function pending() {
  return h("span", { class: "pending" }, "Translation pending");
}

// ---------------------------------------------------------------- sections

function titleBlock(d) {
  const { card } = d;
  const name = (card.name_en || "").trim();
  return h(
    "div",
    { class: "d-title" },
    h(
      "div",
      { class: "d-meta" },
      d.numbers.map((n, i) => h("span", { class: `mono${i ? " muted" : ""}` }, n.number)),
      h("span", { "aria-hidden": "true" }, "·"),
      h("span", {}, card.type_name),
      h("span", { "aria-hidden": "true" }, "·"),
      colorDots(d.colors),
    ),
    h("div", { class: "d-name" }, h("h2", { class: name ? "" : "missing" }, name || "No English name"), badges(card.name_status, card.name_source)),
    jp(card.name_jp, "d-name-jp"),
  );
}

/** Legality (ADR 0017): the badges, the copy limit and where the rule comes from. */
function legalityBlock(card) {
  const notes = [];
  if (card.banned) notes.push("Banned: a deck may not hold this card.");
  else {
    notes.push(card.legal.standard ? "Legal in Standard (a printing has a block icon letter) and in Eternal." : "Legal in Eternal only: no printing has a block icon letter, so it is not Standard-legal.");
    if (card.mark === "limited") notes.push(`Limited to ${card.maxCopies} ${card.maxCopies === 1 ? "copy" : "copies"} per deck.`);
    else if (card.mark === "unlimited") notes.push("Unlimited: a deck may hold any number of copies.");
    else notes.push(`Up to ${card.maxCopies} copies per deck.`);
  }
  if (card.regSource) {
    const from = card.regSource === "type_mark" ? "the official list mark on the card type" : "the card text";
    notes.push(`Rule from ${from}; regulation as of ${card.regAsOf}.`);
  }
  return h("section", { class: "legality", "aria-label": "Deck legality" }, h("strong", {}, "Legality"), legalityBadges(card), h("p", { class: "muted lg-note" }, notes.join(" ")));
}

/** "+ Add to deck": one copy, by the number shown first (either face of a flip card adds its own number). */
function deckAdd(card, d) {
  const number = d.numbers[0]?.number;
  if (!card || !number) return null;
  const btn = addButton({ ...card, num: number }, { text: true });
  btn.id = "detail-add";
  const flip = d.numbers.some((n) => n.otherFace);
  btn.title = flip ? `Add one copy of ${number}. A flip card is one physical card: add either face, once.` : btn.title;
  btn.addEventListener("click", () => addToActive(card, number));
  return btn;
}

function findingsPanel(d, meta, onReport) {
  const head = h("div", { class: "fp-head" }, h("strong", {}, d.findings.length ? `Findings (${d.findings.length})` : "Findings"), h("span", { class: "muted" }, `from DB ${meta.dataVersion}`));
  if (!d.findings.length) {
    return h("section", { class: "findings clean", "aria-label": "Data-quality findings" }, head, h("p", { class: "fp-clean" }, `No findings for this card in DB ${meta.dataVersion}.`));
  }
  const body = [];
  for (const sev of ["error", "warning", "info"]) {
    const items = d.findings.filter((f) => f.severity === sev);
    if (!items.length) continue;
    body.push(
      h(
        "div",
        { class: "fp-group" },
        h("div", { class: `fp-sev sev-${sev}` }, h("span", { class: "sev-dot" }), `${SEVERITY_LABEL[sev]} (${items.length})`),
        h(
          "ul",
          {},
          items.map((f) =>
            h(
              "li",
              {},
              h("span", { class: "mono fp-rule" }, f.rule),
              h(
                "span",
                { class: "fp-text" },
                h("span", {}, f.title),
                h("span", { class: "mono muted fp-ex" }, f.example),
                f.entityKind ? h("span", { class: "muted fp-ent" }, `${f.entityKind}${f.entityId != null ? ` #${f.entityId}` : ""}`) : null,
              ),
              h("button", { type: "button", class: "btn small", "aria-label": `Report finding ${f.rule}`, onclick: () => onReport(f) }, "Report"),
            ),
          ),
        ),
      ),
    );
  }
  return h("section", { class: "findings", "aria-label": "Data-quality findings" }, head, body);
}

function imageBlock(d, key) {
  const withImage = d.printings.filter((p) => p.image);
  const wrap = h("div", { class: "d-image" });
  const stage = h("div", { class: "img-stage" });
  const caption = h("div", { class: "img-links muted" });
  const page = d.pages[0]?.url;

  const labelOf = (p) => [p.number, p.productCode || p.productName, p.variantCode !== "normal" ? p.variant : "", p.rarity].filter(Boolean).join(" · ");

  const draw = (p) => {
    clear(stage);
    clear(caption);
    const url = p?.image?.large || p?.image?.small || null;
    const alt = `Card image of ${(d.card.name_en || "").trim() || d.card.name_jp}${p ? `, ${labelOf(p)}` : ""}`;
    const fallback = (why) => {
      clear(stage).append(h("div", { class: "img-ph", role: "img", "aria-label": alt }, h("span", {}, why)));
      const target = url || page;
      clear(caption);
      if (target) caption.append(h("a", { href: target, target: "_blank", rel: "noopener noreferrer" }, url ? "Open the image on batspi.com" : "Open the batspi page"));
    };
    if (!IMAGES_ENABLED) return fallback("Images are switched off");
    if (!url) return fallback("No image for this printing");
    const img = h("img", { src: url, alt, referrerpolicy: "no-referrer", loading: "lazy", decoding: "async" });
    img.addEventListener("error", () => fallback("The image could not be loaded"));
    stage.append(img);
    caption.append(h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, "Open the image on batspi.com"));
  };

  wrap.append(stage, caption);
  if (d.printings.length > 1) {
    const sel = h("select", { "aria-label": "Printing shown", class: "img-select" }, d.printings.map((p, i) => h("option", { value: String(i) }, `${labelOf(p)}${p.image ? "" : " (no image)"}`)));
    sel.value = String(Math.max(0, d.printings.indexOf(withImage[0])));
    sel.addEventListener("change", () => draw(d.printings[Number(sel.value)]));
    wrap.prepend(sel);
    draw(d.printings[Number(sel.value)]);
  } else {
    draw(d.printings[0] || null);
  }
  wrap.dataset.key = key;
  return wrap;
}

function gameplay(d) {
  const c = d.card;
  const kv = [];
  kv.push(...row("Type", c.type_name, c.type_mark_jp ? [" ", jp(c.type_mark_jp)] : null));
  kv.push(...row("Colours", colorDots(d.colors)));
  kv.push(...row("Cost", String(c.cost)));
  const reductions = d.reductions.map((r) => `${r.name} × ${r.count}`);
  if (c.reduction_plain != null) reductions.unshift(`Plain × ${c.reduction_plain}`);
  if (reductions.length) kv.push(...row("Reduction", reductions.join(", ")));
  if (d.symbols.length) {
    kv.push(...row("Symbols", d.symbols.map((s) => `${s.name} × ${s.count}`).join(", "), d.symbols.some((s) => s.variantJp || s.colorJp) ? [" ", jp(d.symbols.map((s) => [s.colorJp, s.variantJp].filter(Boolean).join(" ")).filter(Boolean).join(", "))] : null));
  }
  if (c.card_class_en || c.card_class_jp) kv.push(...row("Class", c.card_class_en || h("span", { class: "muted" }, "No English class"), c.card_class_jp ? [" ", jp(c.card_class_jp)] : null));
  if (c.deck_limit != null) kv.push(...row("Deck limit", String(c.deck_limit)));
  if (c.overclock_count_min != null) {
    kv.push(...row("Overclock", `${c.overclock_count_min}+ cores, +${c.overclock_bp_bonus} BP`, c.overclock_condition_jp ? [" ", jp(c.overclock_condition_jp)] : null));
  }
  const parts = [h("dl", { class: "kv" }, kv)];

  if (d.levels.length) {
    parts.push(
      h(
        "table",
        { class: "lv" },
        h("thead", {}, h("tr", {}, h("th", {}, "Level"), h("th", {}, "Cores"), h("th", {}, "BP"), h("th", { class: "jp-col" }, "Condition / note"))),
        h(
          "tbody",
          {},
          d.levels.map((l) =>
            h("tr", {}, h("td", {}, String(l.level)), h("td", {}, l.cores ?? "–"), h("td", {}, l.bp ?? "–"), h("td", { class: "jp-col" }, [l.conditionJp, l.noteJp].filter(Boolean).map((t) => jp(t)))),
          ),
        ),
      ),
    );
  }
  for (const [title, det, cond, extra] of [
    ["Brave fusion", d.brave, d.brave?.conditionEn, d.brave?.bpBonus != null ? `BP bonus +${d.brave.bpBonus}` : ""],
    ["Ultimate summon", d.ultimate, d.ultimate?.conditionEn, ""],
  ]) {
    if (!det) continue;
    parts.push(
      h(
        "div",
        { class: "sub" },
        h("div", { class: "sub-head" }, h("strong", {}, title), det.conditionEn || det.conditionJp ? badges(det.status, det.source) : null),
        cond ? h("p", {}, cond) : det.conditionJp ? pending() : h("p", { class: "muted" }, "No condition"),
        extra ? h("p", { class: "muted" }, extra) : null,
        det.conditionJp ? jp(det.conditionJp, "block") : null,
      ),
    );
  }
  return group("Gameplay", ...parts);
}

function effectsGroup(d) {
  if (!d.effects.length) return group("Effects", h("p", { class: "muted" }, "This card has no effects."));
  return group(
    "Effects",
    h(
      "ol",
      { class: "effects" },
      d.effects.map((e) => {
        const text = (e.textEn || "").trim();
        return h(
          "li",
          {},
          h(
            "div",
            { class: "ef-head" },
            h("span", { class: "ef-pos mono" }, `#${e.position}`),
            h("span", { class: "chip" }, e.kindName),
            e.timingEn ? h("strong", {}, e.timingEn) : e.timingJp ? h("span", { class: "muted" }, "No English timing") : null,
            e.levels.length ? h("span", { class: "muted" }, levelSpan(e.levels)) : null,
            e.keywords.map((k) => h("span", { class: "chip kw", title: k.parameterJp ? "Has a parameter" : null }, k.name)),
            h("span", { class: "spacer" }),
            badges(e.status, e.source),
          ),
          text ? h("p", { class: "ef-text" }, text) : h("p", { class: "ef-text" }, pending()),
          h("div", { class: "jp block" }, h("span", { class: "lang-tag" }, "JA"), h("span", { lang: "ja" }, [e.timingJp, e.textJp].filter(Boolean).join("\n")), e.keywords.some((k) => k.parameterJp) ? h("span", { lang: "ja", class: "muted" }, e.keywords.filter((k) => k.parameterJp).map((k) => `${k.name}: ${k.parameterJp}`).join("\n")) : null),
        );
      }),
    ),
  );
}

function familiesGroup(d) {
  return group(
    "Families",
    d.families.length
      ? h(
          "ul",
          { class: "plain" },
          d.families.map((f) => h("li", {}, f.nameEn ? h("span", {}, f.nameEn) : h("span", { class: "muted" }, "No English name"), " ", badges(f.status, f.source), " ", jp(f.nameJp))),
        )
      : h("p", { class: "muted" }, "No families."),
  );
}

function flavorGroup(d) {
  const c = d.card;
  if (!c.flavor_text_jp && !c.flavor_text_en) return null;
  const text = (c.flavor_text_en || "").trim();
  return group(
    "Flavor text",
    h("div", { class: "sub-head" }, badges(c.flavor_status, c.flavor_source)),
    text ? h("p", { class: "flavor" }, text) : h("p", {}, pending()),
    c.flavor_text_jp ? jp(c.flavor_text_jp, "block") : null,
    c.flavor_note_jp ? jp(c.flavor_note_jp, "block") : null,
  );
}

function printingsGroup(d) {
  const byNumber = d.numbers.map((n) => ({ n, list: d.printings.filter((p) => p.numberId === n.id) }));
  return group(
    "Identity and printings",
    d.numbers.length > 1 ? h("p", { class: "muted" }, `This card has ${d.numbers.length} numbers.`) : null,
    ...byNumber.map(({ n, list }) =>
      h(
        "div",
        { class: "num" },
        h("div", { class: "mono num-head" }, n.number),
        n.otherFace
          ? h("p", { class: "other-face" }, "Other face: ", h("a", { href: `#/card/${n.otherFace.cardId}`, title: "Open the other face" }, h("span", { class: "mono" }, n.otherFace.number), " ", n.otherFace.nameEn || h("span", { class: "muted" }, "No English name")), h("span", { class: "jp" }, " ", jp(n.otherFace.nameJp)))
          : null,
        list.length
          ? h(
              "table",
              { class: "pr" },
              h("thead", {}, h("tr", {}, ["Product", "Rarity", "Variant", "Icon", "Detail / note"].map((t) => h("th", { class: t.startsWith("Detail") ? "jp-col" : "" }, t)))),
              h(
                "tbody",
                {},
                list.map((p) =>
                  h(
                    "tr",
                    {},
                    h("td", {}, h("a", { href: `#/set/${p.productId}`, title: "Open the set view" }, h("span", { class: "mono" }, p.productCode || ""), " ", p.productName || h("span", { class: "muted" }, "No English name")), h("span", { class: "jp" }, " ", jp(p.productNameJp))),
                    h("td", {}, rarityBadge(p.rarity)),
                    h("td", {}, p.variant),
                    h("td", {}, p.blockIcon || "–"),
                    h("td", { class: "jp-col" }, [p.detailJp, p.noteJp].filter(Boolean).map((t) => jp(t))),
                  ),
                ),
              ),
            )
          : h("p", { class: "muted" }, "No printings."),
      ),
    ),
    d.printings.some((p) => p.illustrator) ? h("p", { class: "muted" }, `Illustrator: ${[...new Set(d.printings.map((p) => p.illustrator).filter(Boolean))].join(", ")}`) : null,
    d.credits.length ? h("dl", { class: "kv" }, d.credits.flatMap((c) => row(c.name, h("span", { class: "jp" }, jp(c.roleJp)), c.note ? ` (${c.note})` : ""))) : null,
  );
}

function provenanceGroup(d, meta) {
  return group(
    "Provenance",
    h(
      "dl",
      { class: "kv" },
      ...row("Database", `${meta.dataVersion}, schema ${meta.schemaVersion}`),
      ...d.pages.flatMap((p) => row("Source page", h("a", { href: p.url, target: "_blank", rel: "noopener noreferrer" }, p.url), h("div", { class: "muted" }, `${p.source}, fetched ${p.fetchedAt}, parser ${p.parser}`))),
      d.pages.length ? null : row("Source page", h("span", { class: "muted" }, "None recorded")),
    ),
  );
}

// ---------------------------------------------------------------- report fields

/** The values the "Report a problem" dialog can point at. */
function reportFields(d) {
  const c = d.card;
  const fields = [
    { label: "Name (English)", value: c.name_en || "" },
    { label: "Name (Japanese)", value: c.name_jp },
    { label: "Card type", value: c.type_name },
    { label: "Colours", value: d.colors.map((x) => x.name).join(", ") },
    { label: "Cost / reduction", value: [`cost ${c.cost}`, ...d.reductions.map((r) => `${r.name} × ${r.count}`)].join(", ") },
    { label: "Levels / BP", value: d.levels.map((l) => `Lv${l.level}: ${l.cores ?? "?"} cores, ${l.bp ?? "?"} BP`).join("; ") },
    { label: "Families", value: d.families.map((f) => f.nameEn || f.nameJp).join(", ") },
  ];
  for (const e of d.effects) {
    fields.push({ label: `Effect ${e.position} · timing`, value: e.timingEn || e.timingJp || "" });
    fields.push({ label: `Effect ${e.position} · text`, value: e.textEn || `(pending) ${e.textJp}` });
  }
  fields.push({ label: "Flavor text", value: c.flavor_text_en || c.flavor_text_jp || "" });
  fields.push({ label: "Printings", value: d.printings.map((p) => `${p.number} ${p.productCode || ""} ${p.rarity || ""} ${p.variant}`.replace(/\s+/g, " ")).join("; ") });
  fields.push({ label: "Image", value: d.printings.map((p) => p.image?.large || p.image?.small).filter(Boolean)[0] || "(no image)" });
  fields.push({ label: "Other", value: "" });
  return fields;
}

// ---------------------------------------------------------------- the view

export function initDetail(ctx) {
  const el = document.getElementById("view-detail");
  const extra = document.getElementById("header-extra");
  const mq = window.matchMedia(WIDE);
  let original = storedOriginal();
  let current = null;

  const setPanel = (on) => {
    el.classList.toggle("panel", on);
    document.body.classList.toggle("panel-open", on);
    const browse = document.getElementById("view-browse");
    if (on) {
      document.documentElement.style.setProperty("--header-h", `${document.querySelector(".app-header").offsetHeight}px`);
      // Keep the list behind the panel: bring the browse state up if the page opened on this card.
      getView("browse")?.show(parseRoute(browseHash()), ctx);
      browse.hidden = false;
    }
  };

  const report = (spec) =>
    openReport({
      number: current.numbers[0]?.number || "",
      card: (current.card.name_en || "").trim() || current.card.name_jp,
      id: current.card.id,
      fields: reportFields(current),
      dbVersion: `${ctx.meta.dataVersion} (schema ${ctx.meta.schemaVersion})`,
      ...spec,
    });

  const reportBtn = h("button", { type: "button", class: "btn", onclick: () => current && report({}) }, "Report a problem");

  register("card", {
    el,
    show(route) {
      const d = loadCard(ctx.db, route.id);
      current = d;
      el.scrollTop = 0;
      const wide = mq.matches;
      setPanel(wide);
      if (wide) actions.select(route.id);
      if (!d) {
        clear(el).append(h("a", { class: "back", href: browseHash() }, "← Back to the list"), h("div", { class: "placeholder" }, h("h1", {}, `Card ${route.id} not found`), h("p", { class: "muted" }, "This database has no card with that id.")));
        clear(extra);
        return;
      }
      const root = h("article", { class: `detail-card${original ? " show-original" : ""}`, "aria-label": `Card ${d.numbers[0]?.number || route.id}` });
      const toggle = h("button", { type: "button", role: "switch", class: "switch", "aria-checked": String(original) }, h("span", { class: "sw-track" }, h("span", { class: "sw-knob" })), "Show original");
      toggle.addEventListener("click", () => {
        original = !original;
        root.classList.toggle("show-original", original);
        toggle.setAttribute("aria-checked", String(original));
        storeOriginal(original);
      });
      const page = d.pages[0]?.url;
      root.append(
        h(
          "div",
          { class: "d-bar" },
          h("a", { class: "back", href: browseHash() }, wide ? "Close" : "← Results"),
          h("span", { class: "spacer" }),
          toggle,
        ),
        h(
          "div",
          { class: "d-body" },
          titleBlock(d),
          legalityBlock(ctx.catalog.byId.get(route.id)),
          h(
            "div",
            { class: "d-actions" },
            deckAdd(ctx.catalog.byId.get(route.id), d),
            page ? h("a", { class: "btn primary", href: page, target: "_blank", rel: "noopener noreferrer" }, "Open the batspi page") : h("span", { class: "muted" }, "No batspi page recorded"),
            h("button", { type: "button", class: "btn", onclick: () => report({}) }, "Report a problem"),
          ),
          findingsPanel(d, ctx.meta, (f) => report({ field: "Other", finding: f.rule, what: `${f.rule}: ${f.title}\nExample: ${f.example}\n` })),
          h("div", { class: "d-cols" }, imageBlock(d, `img-${route.id}`), h("div", { class: "d-groups" }, gameplay(d), effectsGroup(d), familiesGroup(d), flavorGroup(d), printingsGroup(d), provenanceGroup(d, ctx.meta))),
        ),
      );
      clear(el).append(root);
      clear(extra).append(reportBtn);
      document.title = `${d.numbers[0]?.number || "Card"} ${(d.card.name_en || "").trim()} · BS Database`.trim();
    },
    hide() {
      current = null;
      setPanel(false);
      document.getElementById("view-browse").hidden = true;
      clear(extra);
      document.title = "BS Database: Japanese Battle Spirits card database";
    },
  });
}
