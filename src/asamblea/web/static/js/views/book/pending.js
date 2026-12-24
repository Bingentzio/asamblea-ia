// What is still to do in the book: decisions to look back at and tasks, by urgency.
import { api } from "../../api.js";
import { shortDate } from "../../dates.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { followUpForm, formButtons } from "./forms.js";

// Of each list of what is pending, how many show before "show all".
const PENDING_SHOWN = 3;

export function pending(ctx, book) {
  const overdue = book.tasks.filter((k) => k.overdue);
  const coming = book.tasks.filter((k) => !k.overdue && k.due_date);
  const undated = book.tasks.filter((k) => !k.due_date);
  const nothing = !book.tasks.length && !book.checks.length;
  return [
    h("h2", {}, t("ui.book.pending")),
    h("p", { class: "muted small" }, nothing ? t("ui.book.nothing_pending") : t("ui.book.pending_hint")),
    group(ctx, "checks", book.checks, (c) => check(ctx, c)),
    group(ctx, "overdue", overdue, (k) => task(ctx, k)),
    group(ctx, "coming", coming, (k) => task(ctx, k)),
    group(ctx, "undated", undated, (k) => task(ctx, k)),
  ];
}

/** One list of what is pending, with its count; the first few, and the rest on request. */
function group(ctx, key, items, draw) {
  const { state, render } = ctx;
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

function check(ctx, c) {
  const { state, edit, isEditing } = ctx;
  const entry = state.book.entries.find((e) => e.review_id === c.review_id);
  // The form opens here, beside its button: the minutes may be hidden by a search.
  return h(
    "li",
    { class: "book-task" },
    h("a", { class: "book-task-text", href: `#/revision/${c.review_id}/acta` }, c.question),
    h("small", { class: "muted" }, t("ui.book.check_due", { number: c.number, date: shortDate(c.check_on) })),
    isEditing("check", c.review_id) ? followUpForm(ctx, { review_id: c.review_id }) : h(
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

function task(ctx, k) {
  const { state, act, edit, isEditing } = ctx;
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
          formButtons(ctx),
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
