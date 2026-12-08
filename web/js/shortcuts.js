// Keyboard shortcuts and their help dialog.
import { actions } from "./browse.js";
import { clear, h } from "./dom.js";
import { browseHash, parseRoute } from "./router.js";
import { toggleTheme } from "./theme.js";

const SHORTCUTS = [
  ["/", "Focus the search"],
  ["j / k", "Next / previous card"],
  ["Enter", "Open the selected card"],
  ["g", "Toggle table and grid"],
  ["t", "Toggle the theme"],
  ["Esc", "Close, clear the search, or go back"],
  ["?", "Show this help"],
];

function isTyping(target) {
  return target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
}

export function initShortcuts() {
  const dialog = document.getElementById("help");
  const list = clear(document.getElementById("help-list"));
  for (const [key, text] of SHORTCUTS) list.append(h("dt", {}, ...key.split(" / ").flatMap((k, i) => (i ? [" / ", h("kbd", {}, k)] : [h("kbd", {}, k)]))), h("dd", {}, text));

  const openHelp = () => {
    if (!dialog.open) dialog.showModal();
  };
  document.getElementById("help-btn").addEventListener("click", openHelp);

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || dialog.open) return;
    const browsing = parseRoute().name === "browse";
    if (e.key === "Escape") {
      if (isTyping(e.target) && e.target.id !== "search") return e.target.blur();
      if (browsing && actions.escape()) e.preventDefault();
      else if (!browsing) location.hash = browseHash();
      return;
    }
    if (isTyping(e.target)) return;
    switch (e.key) {
      case "/":
        if (!browsing) return;
        e.preventDefault();
        actions.focusSearch();
        break;
      case "j":
      case "k":
        if (browsing) actions.move(e.key === "j" ? 1 : -1);
        else if (parseRoute().name === "card") {
          // The detail panel follows the list selection (#186).
          actions.move(e.key === "j" ? 1 : -1);
          actions.openSelected();
        }
        break;
      case "Enter":
        if (browsing && !(e.target instanceof HTMLButtonElement || e.target instanceof HTMLAnchorElement)) actions.openSelected();
        break;
      case "g":
        if (browsing) actions.toggleView();
        break;
      case "t":
        toggleTheme();
        break;
      case "?":
        e.preventDefault();
        openHelp();
        break;
      default:
    }
  });
}
