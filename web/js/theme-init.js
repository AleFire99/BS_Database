// Runs before first paint (classic script) so the saved theme does not flash.
try {
  const saved = localStorage.getItem("corecheck.theme");
  if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
} catch (e) {
  // localStorage can be blocked; the system theme then applies.
}
