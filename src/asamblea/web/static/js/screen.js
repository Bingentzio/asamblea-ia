// What every screen has in common: it draws into <main>, but only while the
// person is on it. An answer that arrives after they left draws nothing.
import { errorBox } from "./components.js";
import { h, mount } from "./dom.js";
import { t } from "./texts.js";

export function createScreen(main) {
  let open = true;
  return {
    /** Replace the screen's content, unless the person has left it. */
    draw(...children) {
      if (open) mount(main, ...children);
    },
    /** Before the first data arrives: "Cargando…", or the error with a retry button. */
    drawWaiting(error, retry) {
      this.draw(error ? errorBox(error, retry) : h("p", { class: "muted" }, t("ui.common.loading")));
    },
    close() {
      open = false;
    },
  };
}
