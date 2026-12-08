// Small modal dialogs and toasts (no DOM state beyond the element itself).
import { h } from "./dom.js";

/** Show a native <dialog>; resolves with the value passed to close(), or null when dismissed. */
function modal(title, body, buttons) {
  return new Promise((resolve) => {
    const dialog = h("dialog", { class: "dialog", "aria-labelledby": "dlg-title" });
    let result = null;
    const form = h("form", { method: "dialog" }, h("h2", { id: "dlg-title" }, title), body, h("div", { class: "dlg-actions" }, buttons(dialog, (v) => (result = v))));
    dialog.append(form);
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(result);
    });
    document.body.append(dialog);
    dialog.showModal();
  });
}

/**
 * Ask for text and/or a choice. fields: [{key, label, value, options?: [[value, label]]}].
 * Resolves with {key: value} or null when cancelled.
 */
export function askDialog({ title, fields, confirm = "OK" }) {
  const inputs = fields.map((f) => {
    const control = f.options
      ? h("select", { name: f.key }, f.options.map(([v, l]) => h("option", { value: v }, l)))
      : h("input", { name: f.key, type: "text", autocomplete: "off", spellcheck: "false", maxlength: "80" });
    control.value = f.value ?? "";
    return { f, control, label: h("label", { class: "select dlg-field" }, h("span", {}, f.label), control) };
  });
  const body = h("div", { class: "dlg-fields" }, inputs.map((i) => i.label));
  const first = inputs[0]?.control;
  return modal(title, body, (dialog, set) => {
    const ok = h("button", { type: "submit", class: "btn primary", value: "ok" }, confirm);
    ok.addEventListener("click", (e) => {
      const values = Object.fromEntries(inputs.map((i) => [i.f.key, i.control.value.trim()]));
      if (inputs.some((i) => i.f.required !== false && !i.f.options && i.control.value.trim() === "")) {
        e.preventDefault();
        first?.focus();
        return;
      }
      set(values);
    });
    queueMicrotask(() => first?.focus());
    return [h("button", { type: "submit", class: "btn", value: "cancel" }, "Cancel"), ok];
  });
}

/** Resolves true when confirmed. */
export async function confirmDialog({ title, text, confirm = "Delete" }) {
  const result = await modal(title, h("p", { class: "muted" }, text), (dialog, set) => {
    const ok = h("button", { type: "submit", class: "btn primary danger", value: "ok" }, confirm);
    ok.addEventListener("click", () => set(true));
    return [h("button", { type: "submit", class: "btn", value: "cancel", autofocus: true }, "Cancel"), ok];
  });
  return result === true;
}

let toastTimer = 0;

/** A short message in the live region #toast. */
export function toast(message, { href = null, label = "Open" } = {}) {
  const box = document.getElementById("toast");
  box.replaceChildren(h("span", {}, message), href ? h("a", { href }, label) : null);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), 3500);
}
