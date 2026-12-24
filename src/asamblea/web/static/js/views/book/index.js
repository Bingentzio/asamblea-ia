// The minutes book of a project: every minutes, newest first and by month, with a search,
// filters and pages; and at the side, what is still to do, in short lists: decisions whose
// date to look back on has come, and tasks overdue, coming and without a date. Approved
// minutes never change: a task done or how a decision worked out is kept apart.
// This file loads, searches and lays the screen out; entries.js and pending.js draw its
// two columns and forms.js the forms they share.
import { api } from "../../api.js";
import { errorBox } from "../../components.js";
import { h } from "../../dom.js";
import { actions, createScreen } from "../../screen.js";
import { t } from "../../texts.js";
import { projectSwitcher } from "../project/index.js";
import { PAGE, entries, filterOf, filters } from "./entries.js";
import { pending } from "./pending.js";

// Typing in the search waits this long before asking the server.
const SEARCH_DELAY = 250;

export function showMinutesBook(main, projectId) {
  const screen = createScreen(main);
  const state = {
    project: null,
    book: null,
    query: "",
    error: null, // Loading failed: the whole screen shows it.
    editing: null, // { kind: "task" | "follow", id }: the one open form.
    draft: {},
    filter: "all",
    shown: PAGE, // How many minutes are shown, of those that pass the filter.
    opened: new Set(), // Lists of what is pending shown whole.
  };
  const run = actions(state, () => render());
  // What the parts of the screen need from it.
  const ctx = { state, render, act, edit, isEditing };
  let searchTimer = null;
  let asked = 0; // Searches answer out of order; only the latest counts.

  load();
  return () => {
    clearTimeout(searchTimer);
    screen.close();
  };

  async function load() {
    const mine = ++asked;
    try {
      const [project, book] = await Promise.all([
        state.project ?? api.get(`/api/projects/${projectId}`),
        api.get(`/api/projects/${projectId}/book?q=${encodeURIComponent(state.query)}`),
      ]);
      if (mine !== asked) return; // A newer search is on its way: this answer is old.
      Object.assign(state, { project, book, error: null, searchError: null });
      // A search may leave the chosen filter with nothing: back to all, so a chip stays pressed.
      if (!book.entries.some((e) => filterOf(e) === state.filter)) state.filter = "all";
    } catch (error) {
      if (mine !== asked) return;
      // With the book on the screen, what is shown belongs to an earlier search: say so.
      if (state.book) state.searchError = error;
      else state.error = error;
    }
    render();
  }

  function search(value) {
    state.query = value;
    state.shown = PAGE;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(load, SEARCH_DELAY);
  }

  /** Run a change, close the form and read the book again. */
  function act(change) {
    return run(async () => {
      await change();
      state.editing = null;
      await load();
    });
  }

  function edit(kind, id, draft) {
    state.editing = { kind, id };
    state.draft = draft;
    render();
  }

  function isEditing(kind, id) {
    return state.editing?.kind === kind && state.editing.id === id;
  }

  // --- the screen --------------------------------------------------------------------------

  function render() {
    if (!state.book) return screen.drawWaiting(state.error, load);
    const { project, book } = state;
    screen.draw(
      h(
        "header",
        { class: "page-header" },
        h(
          "div",
          {},
          // Whose book it is, first: each project has its own.
          h(
            "p",
            { class: "book-project" },
            h("span", { class: "muted" }, t("ui.book.of_project")),
            h("a", { href: `#/proyecto/${projectId}` }, project.name),
            projectSwitcher(project, (id) => `#/proyecto/${id}/actas`),
          ),
          h("h1", {}, t("ui.book.title")),
          h("p", { class: "muted" }, t("ui.book.subtitle")),
        ),
        h("div", {}, h("a", { class: "button primary", href: `#/proyecto/${projectId}` }, t("ui.book.convene"))),
      ),
      h(
        "label",
        { class: "book-search" },
        h("span", { class: "label" }, t("ui.book.search")),
        h("input", {
          type: "search",
          value: state.query,
          placeholder: t("ui.book.search_placeholder"),
          onInput: (event) => search(event.target.value),
        }),
      ),
      state.actionError ? errorBox(state.actionError) : null,
      state.searchError
        ? h("div", { class: "notice error", role: "alert" }, t("ui.book.search_failed"), errorBox(state.searchError))
        : null,
      h(
        "div",
        { class: "book-layout" },
        h(
          "section",
          { class: "book-entries", "aria-label": t("ui.book.entries") },
          book.entries.length ? filters(ctx, book) : null,
          entries(ctx, book),
        ),
        h("aside", { class: "book-side", "aria-label": t("ui.book.pending") }, pending(ctx, book)),
      ),
    );
  }
}
