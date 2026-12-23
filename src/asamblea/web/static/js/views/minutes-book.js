// The minutes book of a project: every minutes, newest first and by month, with a search,
// filters and pages; and at the side, what is still to do, in short lists: decisions whose
// date to look back on has come, and tasks overdue, coming and without a date. Approved minutes never change: a task done or how a decision worked out
// is kept apart.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { createScreen } from "../screen.js";
import { t } from "../texts.js";
import { projectSwitcher } from "./project/index.js";

const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const DECISION_ICON = { accepted: "✓", pending: "!", rejected: "✕" };
const RESULTS = ["pending", "worked", "mixed", "failed"];
const RESULT_COLOUR = { worked: "support", mixed: "qualify", failed: "rebut" };
// Typing in the search waits this long before asking the server.
const SEARCH_DELAY = 250;
// A long book is shown in pages, and each list of what is pending shows its first few.
const PAGE = 25;
const PENDING_SHOWN = 3;
// The filters over the minutes: what the decision was, or not approved yet.
const FILTERS = ["all", "draft", "accepted", "rejected", "pending"];

function filterOf(entry) {
  return entry.minutes_status === "approved" ? entry.decision : "draft";
}

/** "23 dic 2026": the date in the margin of each minutes. */
function shortDate(iso) {
  const day = iso.length > 10 ? new Date(iso) : new Date(`${iso}T00:00:00`);
  return day.toLocaleDateString(t("ui.common.locale"), { day: "numeric", month: "short", year: "numeric" });
}

/** "diciembre de 2026": the heading over the minutes of each month. */
function monthOf(iso) {
  const day = iso.length > 10 ? new Date(iso) : new Date(`${iso}T00:00:00`);
  const text = day.toLocaleDateString(t("ui.common.locale"), { month: "long", year: "numeric" });
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * "22 de diciembre de 2026", from a day ("2026-12-22") or a moment in UTC
 * ("2026-12-22T23:30:00+00:00"), which is shown on the person's own day.
 */
export function longDate(iso) {
  if (!iso) return "";
  const day = iso.length > 10 ? new Date(iso) : new Date(`${iso}T00:00:00`);
  return day.toLocaleDateString(t("ui.common.locale"), { day: "numeric", month: "long", year: "numeric" });
}

export function showMinutesBook(main, projectId) {
  const screen = createScreen(main);
  const state = {
    project: null,
    book: null,
    query: "",
    error: null, // Loading failed: the whole screen shows it.
    actionError: null, // An action failed: shown above the lists.
    editing: null, // { kind: "task" | "follow", id }: the one open form.
    draft: {},
    filter: "all",
    shown: PAGE, // How many minutes are shown, of those that pass the filter.
    opened: new Set(), // Lists of what is pending shown whole.
  };
  let searchTimer = null;

  load();
  return () => {
    clearTimeout(searchTimer);
    screen.close();
  };

  async function load() {
    try {
      const [project, book] = await Promise.all([
        state.project ?? api.get(`/api/projects/${projectId}`),
        api.get(`/api/projects/${projectId}/book?q=${encodeURIComponent(state.query)}`),
      ]);
      Object.assign(state, { project, book, error: null });
    } catch (error) {
      state.error = error;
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
  async function act(change) {
    try {
      await change();
      state.editing = null;
      state.actionError = null;
      await load();
    } catch (error) {
      state.actionError = error;
      render();
    }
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
      h(
        "div",
        { class: "book-layout" },
        h(
          "section",
          { class: "book-entries", "aria-label": t("ui.book.entries") },
          book.entries.length ? filters(book) : null,
          entries(book),
        ),
        h("aside", { class: "book-side", "aria-label": t("ui.book.pending") }, pending(book)),
      ),
    );
  }

  function filters(book) {
    const count = (f) => (f === "all" ? book.entries.length : book.entries.filter((e) => filterOf(e) === f).length);
    return h(
      "div",
      { class: "chips book-filters", role: "group", "aria-label": t("ui.book.filter") },
      FILTERS.filter((f) => f === "all" || count(f)).map((f) =>
        h(
          "button",
          {
            type: "button",
            class: "chip",
            "aria-pressed": String(state.filter === f),
            onClick: () => {
              state.filter = f;
              state.shown = PAGE;
              render();
            },
          },
          t(`ui.book.filters.${f}`),
          h("span", { class: "chip-count" }, count(f)),
        ),
      ),
    );
  }

  function entries(book) {
    if (!book.entries.length) {
      return h("p", { class: "muted" }, state.query ? t("ui.book.nothing_found") : t("ui.book.empty"));
    }
    const chosen = book.entries.filter((e) => state.filter === "all" || filterOf(e) === state.filter);
    const visible = chosen.slice(0, state.shown);
    // Grouped by month, newest first, as the pages of a book.
    const months = [];
    for (const e of visible) {
      const month = monthOf(e.date);
      if (months.at(-1)?.month !== month) months.push({ month, entries: [] });
      months.at(-1).entries.push(e);
    }
    const left = chosen.length - visible.length;
    return [
      ...months.map((m) =>
        h(
          "div",
          { class: "book-month" },
          h("h2", { class: "book-month-title" }, m.month),
          h("ol", { class: "book-list" }, m.entries.map(entry)),
        ),
      ),
      left
        ? h(
            "button",
            { type: "button", class: "book-more", onClick: () => ((state.shown += PAGE), render()) },
            t("ui.book.show_more", { count: Math.min(left, PAGE), left }),
          )
        : null,
    ];
  }

  function entry(e) {
    const approved = e.minutes_status === "approved";
    const editing = isEditing("follow", e.review_id);
    return h(
      "li",
      { class: "book-entry" },
      h(
        "div",
        { class: "book-margin" },
        h("span", { class: "book-number" }, approved ? t("ui.book.number", { number: e.number }) : t("ui.book.draft")),
        h("small", { class: "muted" }, shortDate(e.date)),
      ),
      h(
        "div",
        { class: "book-entry-text" },
        h("a", { class: "book-question", href: `#/revision/${e.review_id}/acta` }, e.question),
        e.headline ? h("p", { class: "book-headline", title: e.headline }, e.headline) : null,
        followUpLine(e),
        e.archived ? h("small", { class: "muted" }, t("ui.book.archived")) : null,
        editing ? followUpForm(e) : null,
      ),
      h(
        "div",
        { class: "book-entry-side" },
        statusBadge(e),
        approved && !editing
          ? h(
              "button",
              {
                type: "button",
                class: "link small",
                onClick: () =>
                  edit("follow", e.review_id, {
                    check_on: e.follow_up?.check_on ?? "",
                    result: e.follow_up?.result ?? "pending",
                    note: e.follow_up?.note ?? "",
                  }),
              },
              e.follow_up ? t("ui.book.change_follow_up") : t("ui.book.look_back"),
            )
          : null,
      ),
    );
  }

  function statusBadge(e) {
    if (e.minutes_status !== "approved") {
      return h("span", { class: "badge book-status c-qualify" }, h("span", { "aria-hidden": "true" }, "!"), t("ui.book.not_approved"));
    }
    return h(
      "span",
      { class: `badge book-status c-${DECISION_COLOUR[e.decision]}` },
      h("span", { "aria-hidden": "true" }, DECISION_ICON[e.decision]),
      t(`decisions.${e.decision}`),
    );
  }

  /** "Revisar el 1 de marzo de 2027", or how it worked out, with the note. */
  function followUpLine(e) {
    const f = e.follow_up;
    if (!f || isEditing("follow", e.review_id)) return null;
    if (f.result !== "pending") {
      return h(
        "p",
        { class: `small follow-up c-${RESULT_COLOUR[f.result]}` },
        h("b", {}, t(`ui.book.results.${f.result}`)),
        f.note ? ` ${f.note}` : "",
      );
    }
    return f.check_on ? h("p", { class: "small muted follow-up" }, t("ui.book.check_on", { date: longDate(f.check_on) })) : null;
  }

  function followUpForm(e) {
    const d = state.draft;
    return h(
      "form",
      {
        class: "book-form",
        onSubmit: (event) => {
          event.preventDefault();
          act(() =>
            api.put(`/api/reviews/${e.review_id}/follow-up`, { check_on: d.check_on || null, result: d.result, note: d.note }),
          );
        },
      },
      h(
        "label",
        {},
        h("span", { class: "label" }, t("ui.book.check_on_label")),
        h("input", { type: "date", value: d.check_on, onInput: (event) => (d.check_on = event.target.value) }),
      ),
      h(
        "label",
        {},
        h("span", { class: "label" }, t("ui.book.result_label")),
        h(
          "select",
          { onChange: (event) => (d.result = event.target.value) },
          RESULTS.map((r) => h("option", { value: r, selected: r === d.result }, t(`ui.book.results.${r}`))),
        ),
      ),
      h(
        "label",
        { class: "wide" },
        h("span", { class: "label" }, t("ui.book.note_label")),
        h("textarea", { rows: 2, value: d.note, onInput: (event) => (d.note = event.target.value) }),
      ),
      formButtons(),
    );
  }

  function formButtons() {
    return h(
      "div",
      { class: "form-buttons" },
      h("button", { type: "submit" }, t("ui.common.save")),
      h("button", { type: "button", class: "link", onClick: () => ((state.editing = null), render()) }, t("ui.common.cancel")),
    );
  }

  // --- what is still to do -----------------------------------------------------------------

  function pending(book) {
    const overdue = book.tasks.filter((k) => k.overdue);
    const coming = book.tasks.filter((k) => !k.overdue && k.due_date);
    const undated = book.tasks.filter((k) => !k.due_date);
    const nothing = !book.tasks.length && !book.checks.length;
    return [
      h("h2", {}, t("ui.book.pending")),
      h("p", { class: "muted small" }, nothing ? t("ui.book.nothing_pending") : t("ui.book.pending_hint")),
      group("checks", book.checks, check),
      group("overdue", overdue, task),
      group("coming", coming, task),
      group("undated", undated, task),
    ];
  }

  /** One list of what is pending, with its count; the first few, and the rest on request. */
  function group(key, items, draw) {
    if (!items.length) return null;
    const whole = state.opened.has(key) || items.length <= PENDING_SHOWN + 1;
    return h(
      "section",
      { class: `book-group book-group-${key}` },
      h("h3", {}, t(`ui.book.groups.${key}`), h("span", { class: "chip-count" }, items.length)),
      h("ul", { class: "book-pending" }, (whole ? items : items.slice(0, PENDING_SHOWN)).map(draw)),
      whole
        ? null
        : h(
            "button",
            { type: "button", class: "link small", onClick: () => (state.opened.add(key), render()) },
            t("ui.book.show_all", { count: items.length }),
          ),
    );
  }

  function check(c) {
    const entry = state.book.entries.find((e) => e.review_id === c.review_id);
    // The form opens here, beside its button: the minutes may be hidden by a search.
    return h(
      "li",
      { class: "book-task" },
      h("a", { class: "book-task-text", href: `#/revision/${c.review_id}/acta` }, c.question),
      h("small", { class: "muted" }, t("ui.book.check_due", { number: c.number, date: shortDate(c.check_on) })),
      isEditing("check", c.review_id) ? followUpForm({ review_id: c.review_id }) : h(
        "button",
        {
          type: "button",
          class: "link small book-task-action",
          onClick: () =>
            edit("check", c.review_id, { check_on: c.check_on, result: "pending", note: entry?.follow_up?.note ?? "" }),
        },
        t("ui.book.note_result"),
      ),
    );
  }

  function task(k) {
    const when = k.due_date
      ? t(k.overdue ? "ui.book.overdue_on" : "ui.book.due_on", { date: shortDate(k.due_date) })
      : t("ui.book.no_date");
    const where = [t("ui.book.from_minutes", { number: k.number }), k.owner, when].filter(Boolean).join(" · ");
    return h(
      "li",
      { class: k.overdue ? "book-task overdue" : "book-task" },
      h("span", { class: "book-task-text", title: k.description }, k.description),
      h(
        "small",
        { class: k.overdue ? "c-rebut" : "muted" },
        k.overdue ? h("span", { "aria-hidden": "true" }, "⚠ ") : null,
        where,
      ),
      isEditing("task", k.id)
        ? h(
            "form",
            {
              class: "book-form",
              onSubmit: (event) => {
                event.preventDefault();
                act(() => api.put(`/api/tasks/${k.id}`, { due_date: state.draft.due_date || null, change_date: true }));
              },
            },
            h(
              "label",
              {},
              h("span", { class: "label" }, t("ui.book.new_date")),
              h("input", {
                type: "date",
                value: state.draft.due_date,
                onInput: (event) => (state.draft.due_date = event.target.value),
              }),
            ),
            formButtons(),
          )
        : h(
            "div",
            { class: "book-actions" },
            h(
              "button",
              { type: "button", class: "link small", onClick: () => act(() => api.put(`/api/tasks/${k.id}`, { done: true })) },
              h("span", { "aria-hidden": "true" }, "✓ "),
              t("ui.book.done"),
            ),
            h(
              "button",
              { type: "button", class: "link small", onClick: () => edit("task", k.id, { due_date: k.due_date ?? "" }) },
              t("ui.book.change_date"),
            ),
          ),
    );
  }
}
