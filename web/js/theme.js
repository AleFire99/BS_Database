// Light/dark theme: system preference by default, manual override in localStorage.
const KEY = "corecheck.theme";
const root = document.documentElement;

export function currentTheme() {
  return root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

export function setTheme(theme) {
  root.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch (e) {
    // Blocked storage: the choice lasts for this page view only.
  }
  syncButton();
}

export function toggleTheme() {
  setTheme(currentTheme() === "dark" ? "light" : "dark");
}

function syncButton() {
  const btn = document.getElementById("theme-btn");
  if (btn) btn.setAttribute("aria-label", currentTheme() === "dark" ? "Switch to the light theme" : "Switch to the dark theme");
}

export function initTheme() {
  const btn = document.getElementById("theme-btn");
  btn.addEventListener("click", toggleTheme);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", syncButton);
  syncButton();
}
