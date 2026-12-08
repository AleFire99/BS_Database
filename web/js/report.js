// "Report a problem" (#186): a dialog that builds a pre-filled link to the
// data-error issue form. The page never posts anything: the visitor submits the
// issue on GitHub. Field ids are the ones in .github/ISSUE_TEMPLATE/data-error.yml
// and CONTRIBUTING.md "Reporting a data error".
import { GITHUB_REPO } from "./config.js";
import { h } from "./dom.js";

/** Whole-link budget. GitHub rejects very long links; the documented limit is about 8,000. */
const MAX_URL = 7600;
const MAX_VALUE = 1500;

function clip(text, max) {
  const s = String(text ?? "").trim();
  return s.length > max ? `${s.slice(0, Math.max(0, max - 1))}…` : s;
}

/**
 * The link to the data-error form. `fields` keys: number, card, url, finding, what, expected.
 * Long values are cut (what first, then the rest) until the link fits.
 */
export function buildReportUrl(fields, repo = GITHUB_REPO) {
  const title = `Data error: ${fields.number}${fields.field ? ` (${fields.field})` : ""}`;
  const make = (limit) => {
    const q = new URLSearchParams({ template: "data-error.yml", title: clip(title, 120) });
    const put = (key, value, max) => {
      const v = clip(value, max);
      if (v) q.set(key, v);
    };
    put("number", fields.number, 60);
    put("card", fields.card, 150);
    put("url", fields.url, 300);
    put("finding", fields.finding, 20);
    put("what", fields.what, limit);
    put("expected", fields.expected, Math.min(limit, 600));
    return `${repo}/issues/new?${q.toString()}`;
  };
  let limit = MAX_VALUE;
  let url = make(limit);
  while (url.length > MAX_URL && limit > 40) {
    limit = Math.floor(limit * 0.7);
    url = make(limit);
  }
  return url;
}

/** The review link to a card, for the `url` field. */
export function cardLink(id) {
  return `${location.origin}${location.pathname}#/card/${id}`;
}

let dialog = null;

/**
 * Open the dialog.
 * @param {{number: string, card: string, id: number, fields: {label: string, value: string}[],
 *          field?: string, finding?: string, what?: string, dbVersion: string}} spec
 */
export function openReport(spec) {
  dialog?.remove();
  const fieldSel = h("select", { id: "rp-field" }, spec.fields.map((f) => h("option", { value: f.label }, f.label)));
  const current = h("output", { class: "rp-current mono", id: "rp-current" });
  const what = h("textarea", { id: "rp-what", rows: "3" });
  const expected = h("input", { id: "rp-expected", type: "text" });
  const finding = h("input", { id: "rp-finding", type: "text", maxlength: "20", placeholder: "Q041" });
  const include = h("input", { id: "rp-include", type: "checkbox" });
  include.checked = true;
  const preview = h("span", { class: "rp-preview mono" });
  const go = h("a", { class: "btn primary", href: "#", target: "_blank", rel: "noopener noreferrer" }, "Continue to GitHub");
  const cancel = h("button", { type: "button", class: "btn" }, "Cancel");
  const close = h("button", { type: "button", class: "icon-btn", "aria-label": "Close" }, "×");

  const byLabel = (label) => spec.fields.find((f) => f.label === label) || spec.fields[0];
  fieldSel.value = byLabel(spec.field || "").label;
  what.value = spec.what || "";
  finding.value = spec.finding || "";

  const current_ = () => byLabel(fieldSel.value);
  const compose = () => {
    const f = current_();
    const value = clip(f.value, 600);
    const lines = [`Field: ${f.label}`, `Current value: ${value || "(empty)"}`, "", what.value.trim()];
    if (include.checked) lines.push("", `Database: ${spec.dbVersion}`);
    return {
      number: spec.number,
      card: spec.card,
      field: f.label,
      url: include.checked ? cardLink(spec.id) : "",
      finding: finding.value.trim().toUpperCase(),
      what: lines.join("\n").trim(),
      expected: expected.value,
    };
  };
  const refresh = () => {
    const fields = compose();
    current.textContent = clip(current_().value, 300) || "(empty)";
    const exp = expected.value.trim();
    preview.textContent = `Data error: ${spec.number} (${fields.field})${exp ? ` → ${clip(exp, 60)}` : ""}`;
    go.href = buildReportUrl(fields);
  };
  for (const el of [fieldSel, what, expected, finding, include]) el.addEventListener("input", refresh);
  fieldSel.addEventListener("change", refresh);

  dialog = h(
    "dialog",
    { class: "dialog report", "aria-labelledby": "rp-title" },
    h(
      "div",
      { class: "rp-head" },
      h("div", {}, h("h2", { id: "rp-title" }, "Report a problem"), h("span", { class: "muted" }, h("span", { class: "mono" }, spec.number), spec.card ? ` · ${spec.card}` : "")),
      close,
    ),
    h("label", { class: "rp-row" }, h("span", {}, "Field"), fieldSel),
    h("div", { class: "rp-row" }, h("span", {}, "Current value"), current),
    h("label", { class: "rp-row" }, h("span", {}, "What is wrong"), what),
    h("label", { class: "rp-row" }, h("span", {}, "Expected value ", h("em", { class: "muted" }, "optional")), expected),
    h("label", { class: "rp-row" }, h("span", {}, "Quality finding ", h("em", { class: "muted" }, "optional")), finding),
    h("label", { class: "check" }, include, h("span", {}, "Include the review link and the database version")),
    h("div", { class: "rp-row" }, h("span", {}, "Issue title preview"), preview),
    h("div", { class: "rp-foot" }, h("span", { class: "muted" }, "Opens a pre-filled GitHub issue in a new tab. You submit it there."), cancel, go),
  );
  document.body.append(dialog);
  const dismiss = () => dialog.close();
  cancel.addEventListener("click", dismiss);
  close.addEventListener("click", dismiss);
  go.addEventListener("click", () => setTimeout(dismiss, 0));
  dialog.addEventListener("close", () => dialog?.remove());
  refresh();
  dialog.showModal();
  what.focus();
}
