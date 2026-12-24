// The minutes of the book: the filter chips and the list, by month.
import { longDate, monthOf, shortDate } from "../../dates.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { followUpForm } from "./forms.js";

const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const DECISION_ICON = { accepted: "✓", pending: "!", rejected: "✕" };
const RESULT_COLOUR = { worked: "support", mixed: "qualify", failed: "rebut" };
// Minutes shown at first, and how many more each time the person asks.
export const PAGE = 25;
const FILTERS = ["all", "draft", "accepted", "rejected", "pending"];

/** The filter a minutes entry falls under: its decision, or "draft" until approved. */
export function filterOf(entry) {
  return entry.minutes_status === "approved" ? entry.decision : "draft";
}

export function filters(ctx, book) {
  const { state, render } = ctx;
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

export function entries(ctx, book) {
  const { state, render } = ctx;
  if (!book.entries.length) {
    return h("p", { class: "muted" }, state.query ? t("ui.book.nothing_found") : t("ui.book.empty"));
  }
  const chosen = book.entries.filter((e) => state.filter === "all" || filterOf(e) === state.filter);
  if (!chosen.length) return h("p", { class: "muted" }, t("ui.book.nothing_found"));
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
        h("ol", { class: "book-list" }, m.entries.map((e) => entry(ctx, e))),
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

function entry(ctx, e) {
  const { edit, isEditing } = ctx;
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
      followUpLine(ctx, e),
      e.archived ? h("small", { class: "muted" }, t("ui.book.archived")) : null,
      editing ? followUpForm(ctx, e) : null,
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
function followUpLine(ctx, e) {
  const { isEditing } = ctx;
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
