// What every screen has in common: it draws into <main>, but only while the
// person is on it. An answer that arrives after they left draws nothing.
import { errorBox } from "./components.js";
import { h, mount } from "./dom.js";
import { t } from "./texts.js";

export function createScreen(main) {
  let open = true;
  return {
    /** Replace the screen's content, unless the person has left it. True if it drew. */
    draw(...children) {
      if (!open) return false;
      const focused = whereFocusIs(main);
      mount(main, ...children);
      focused?.();
      return true;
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

/**
 * Follow a review while it runs: `onChange` is called shortly after any of the events in
 * `types` (several often come together, and one reload is enough for all of them).
 * `on` are events handled one by one, as they come. `onConnection(false)` when the
 * stream is lost (the app was closed, the computer slept) and `onConnection(true)` when
 * it is back; the browser retries by itself. Returns the function that stops it.
 */
export function followReview(reviewId, types, onChange, on = {}, onConnection = null) {
  const events = new EventSource(`/api/reviews/${reviewId}/events`);
  let timer = null;
  let lost = false;
  events.onerror = () => {
    if (lost) return;
    lost = true;
    onConnection?.(false);
  };
  events.onopen = () => {
    if (!lost) return;
    lost = false;
    onConnection?.(true);
    onChange(); // Whatever happened meanwhile was not heard.
  };
  for (const [type, handle] of Object.entries(on)) {
    events.addEventListener(type, (event) => handle(JSON.parse(event.data)));
  }
  for (const type of types) {
    events.addEventListener(type, () => {
      on[`after:${type}`]?.();
      clearTimeout(timer);
      timer = setTimeout(onChange, 120);
    });
  }
  return () => {
    events.close();
    clearTimeout(timer);
  };
}

/**
 * Answers can come back in another order than they were asked in. `latest()` returns a
 * check that is true only while no newer request has been made: an old answer that
 * lands late is dropped instead of drawn over the new one.
 */
export function latestOnly() {
  let asked = 0;
  return () => {
    const mine = ++asked;
    return () => mine === asked;
  };
}

/**
 * A redraw replaces every element, so the focus would fall back to the page and a
 * keyboard user would lose their place. Before drawing, this notes the focused
 * element by what identifies it to the person (its kind, name and text, and the
 * row it is in); it returns a function that, after drawing, focuses its
 * equivalent and puts the cursor back. Null if nothing inside was focused.
 */
function whereFocusIs(main) {
  const element = document.activeElement;
  if (!element || element === main || !main.contains(element)) return null;
  const key = focusKey(element);
  const typing = "selectionStart" in element && typeof element.selectionStart === "number";
  const [start, end] = typing ? [element.selectionStart, element.selectionEnd] : [];
  return () => {
    const same = [...main.querySelectorAll(element.tagName)].find((candidate) => focusKey(candidate) === key);
    if (!same) return;
    same.focus({ preventScroll: true });
    if (typing && typeof same.setSelectionRange === "function") same.setSelectionRange(start, end);
  };
}

function focusKey(element) {
  const row = element.closest("label, li, .tree-row");
  return [
    element.tagName,
    element.type,
    element.id,
    element.name,
    element.getAttribute("aria-label"),
    element.getAttribute("placeholder"),
    element.matches("input, textarea, select") ? "" : element.textContent.trim(),
    row && row !== element ? row.textContent.trim().slice(0, 120) : "",
  ].join("|");
}

/**
 * Something the person does (save, remove, approve…), handled the same on every screen.
 * Actions run one after another: one asked for while another runs waits for it, so
 * nothing the person does is lost (voting and then saving a correction at once, say).
 * While any runs, `state.busy` is true; if one fails, its error stays in
 * `state.actionError` until the next one. Draws before and after.
 * Returns a `run(action)` that resolves to true if the action worked.
 */
export function actions(state, draw) {
  state.busy = false;
  state.actionError = null;
  let queue = Promise.resolve();
  let waiting = 0;
  return function run(action) {
    waiting += 1;
    const done = queue.then(async () => {
      state.busy = true;
      state.actionError = null;
      draw();
      try {
        await action();
        return true;
      } catch (error) {
        state.actionError = error;
        return false;
      } finally {
        waiting -= 1;
        state.busy = waiting > 0;
        draw();
      }
    });
    queue = done;
    return done;
  };
}
