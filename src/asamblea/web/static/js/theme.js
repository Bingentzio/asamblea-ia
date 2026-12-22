// Light or dark. "auto" follows the system; the choice is kept in this browser.
// A plain script, loaded before the styles are used, so the page never flashes
// in the wrong colours. The menu changes it with window.asambleaTheme.choose().
(() => {
  const KEY = "asamblea.theme";
  const system = matchMedia("(prefers-color-scheme: dark)");
  // Storage can be blocked (private mode, strict settings): then the system decides.
  const stored = () => {
    try {
      return localStorage.getItem(KEY);
    } catch {
      return null;
    }
  };
  const chosen = () => stored() || "auto";
  let override = null; // The choice of this visit, if it could not be stored.
  const apply = () => {
    const choice = override ?? chosen();
    const dark = choice === "dark" || (choice === "auto" && system.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  };
  system.addEventListener("change", apply);
  window.asambleaTheme = {
    chosen: () => override ?? chosen(),
    choose(choice) {
      override = choice;
      try {
        if (choice === "auto") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, choice);
      } catch {
        // Not kept for the next visit; it still applies now.
      }
      apply();
    },
  };
  apply();
})();
