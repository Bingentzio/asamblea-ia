// The minutes book of a project: every minutes, newest first, with a search; and at the
// side, what is still to do: tasks (overdue first) and decisions whose date to look back
// on has come. Approved minutes never change: a task done or how a decision worked out
// is kept apart.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { createScreen } from "../screen.js";
import { t } from "../texts.js";

const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const DECISION_ICON = { accepted: "✓", pending: "!", rejected: "✕" };
const RESULTS = ["pending", "worked", "mixed", "failed"];
const RESULT_COLOUR = { worked: "support", mixed: "qualify", failed: "rebut" };
// Typing in the search waits this long before asking the server.
const SEARCH_DELAY = 250;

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
          h("h1", {}, t("ui.book.title")),
          h("p", { class: "muted" }, t("ui.book.subtitle", { name: project.name })),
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
        h("section", { class: "book-entries", "aria-label": t("ui.book.entries") }, entries(book)),
        h("aside", { class: "book-side" }, pending(book)),
      ),
    );
  }

  function entries(book) {
    if (!book.entries.length) {
      return h("p", { class: "muted" }, state.query ? t("ui.book.nothing_found") : t("ui.book.empty"));
    }
    return h("ol", { class: "book-list" }, book.entries.map(entry));
  }

  function entry(e) {
    const approved = e.minutes_status === "approved";
    const heading = approved
      ? t("ui.book.numbered", { number: e.number, date: longDate(e.date) })
      : t("ui.book.draft_of", { date: longDate(e.date) });
    return h(
      "li",
      { class: "book-entry" },
      h(
        "div",
        { class: "book-entry-text" },
        h("small", { class: "muted" }, heading, e.archived ? ` · ${t("ui.book.archived")}` : ""),
        h("a", { class: "book-question", href: `#/revision/${e.review_id}/acta` }, e.question),
        e.headline ? h("p", {}, e.headline) : null,
        followUpLine(e),
        isEditing("follow", e.review_id) ? followUpForm(e) : null,
        approved && !isEditing("follow", e.review_id)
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
      statusBadge(e),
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
    const nothing = !book.tasks.length && !book.checks.length;
    return [
      h("h2", {}, t("ui.book.pending")),
      nothing ? h("p", { class: "muted small" }, t("ui.book.nothing_pending")) : null,
      book.checks.length ? h("ul", { class: "book-pending" }, book.checks.map(check)) : null,
      book.tasks.length ? h("ul", { class: "book-pending" }, book.tasks.map(task)) : null,
      h("p", { class: "muted small" }, t("ui.book.pending_hint")),
    ];
  }

  function check(c) {
    const entry = state.book.entries.find((e) => e.review_id === c.review_id);
    // The form opens here, beside its button: the minutes may be hidden by a search.
    return h(
      "li",
      { class: "book-task" },
      h("strong", {}, c.question),
      h("small", { class: "muted" }, t("ui.book.check_due", { number: c.number, date: longDate(c.check_on) })),
      isEditing("check", c.review_id) ? followUpForm({ review_id: c.review_id }) : h(
        "button",
        {
          type: "button",
          class: "small",
          onClick: () =>
            edit("check", c.review_id, { check_on: c.check_on, result: "pending", note: entry?.follow_up?.note ?? "" }),
        },
        t("ui.book.note_result"),
      ),
    );
  }

  function task(k) {
    const when = k.due_date
      ? t(k.overdue ? "ui.book.overdue_on" : "ui.book.due_on", { date: longDate(k.due_date) })
      : t("ui.book.no_date");
    const where = [t("ui.book.from_minutes", { number: k.number }), k.owner, when].filter(Boolean).join(" · ");
    return h(
      "li",
      { class: k.overdue ? "book-task overdue" : "book-task" },
      h("strong", {}, k.description),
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
              { type: "button", class: "small", onClick: () => act(() => api.put(`/api/tasks/${k.id}`, { done: true })) },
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
