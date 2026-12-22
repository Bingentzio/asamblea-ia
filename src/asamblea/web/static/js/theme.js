// Light or dark. "auto" follows the system; the choice is kept in this browser.
// A plain script, loaded before the styles are used, so the page never flashes
// in the wrong colours. The menu changes it with window.asambleaTheme.choose().
(() => {
  const KEY = "asamblea.theme";
  const system = matchMedia("(prefers-color-scheme: dark)");
  const chosen = () => localStorage.getItem(KEY) || "auto";
  const apply = () => {
    const choice = chosen();
    const dark = choice === "dark" || (choice === "auto" && system.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  };
  system.addEventListener("change", apply);
  window.asambleaTheme = {
    chosen,
    choose(choice) {
      if (choice === "auto") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, choice);
      apply();
    },
  };
  apply();
})();
