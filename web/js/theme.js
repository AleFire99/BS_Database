// Light/dark theme: dark by default (BSS_app look), the light choice is kept in localStorage.
const KEY = "corecheck.theme";
const root = document.documentElement;

export function currentTheme() {
  return root.dataset.theme === "light" ? "light" : "dark";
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
  syncButton();
}
