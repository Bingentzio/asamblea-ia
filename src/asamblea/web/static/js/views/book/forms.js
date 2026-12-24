// The forms of the minutes book: how a decision worked out, and their buttons.
// ctx is what the screen shares with its parts: { state, render, act, edit, isEditing }.
import { api } from "../../api.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const RESULTS = ["pending", "worked", "mixed", "failed"];

export function followUpForm(ctx, e) {
  const { state, act } = ctx;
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
    formButtons(ctx),
  );
}

export function formButtons(ctx) {
  const { state, render } = ctx;
  return h(
    "div",
    { class: "form-buttons" },
    h("button", { type: "submit" }, t("ui.common.save")),
    h("button", { type: "button", class: "link", onClick: () => ((state.editing = null), render()) }, t("ui.common.cancel")),
  );
}
