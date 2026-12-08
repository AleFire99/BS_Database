// Runs before first paint (classic script) so the saved theme does not flash. Dark is the default.
try {
  document.documentElement.dataset.theme = localStorage.getItem("corecheck.theme") === "light" ? "light" : "dark";
} catch (e) {
  document.documentElement.dataset.theme = "dark"; // localStorage can be blocked
}
