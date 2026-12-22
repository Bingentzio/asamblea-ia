// The minutes: the summary first, and the full text (Markdown, as it is
// downloaded) one click away. The full text is where the draft is corrected.
import { h } from "../../dom.js";
import { renderMarkdown } from "../../markdown.js";
import { t } from "../../texts.js";
import { minutesSummary } from "./summary.js";

export function minutesDocument(ctx, approved) {
  return ctx.state.draft === null ? reading(ctx, approved) : correcting(ctx);
}

function reading({ state, redraw }, approved) {
  const { minutes } = state;
  const correct = h(
    "button",
    {
      type: "button",
      class: "link",
      onClick: () => {
        state.draft = minutes.markdown;
        redraw();
      },
    },
    t("ui.minutes.edit"),
  );
  return h(
    "article",
    { class: "minutes-doc" },
    h(
      "div",
      { class: "minutes-grid" },
      minutesSummary(state.view, minutes),
      // Corrected by hand, the full text is the valid version: it is shown open.
      h(
        "details",
        { class: "full-minutes", open: minutes.is_edited },
        h("summary", {}, t("ui.minutes.full_minutes")),
        minutes.is_edited ? h("p", { class: "notice warning" }, t("ui.minutes.edited_note")) : null,
        renderMarkdown(minutes.markdown),
        approved ? null : correct,
      ),
    ),
  );
}

function correcting({ state, redraw, act }) {
  const text = h("textarea", {
    rows: 30,
    class: "mono",
    value: state.draft,
    onInput: (event) => {
      state.draft = event.target.value;
    },
  });
  const cancel = () => {
    state.draft = null;
    redraw();
  };
  const save = async () => {
    if (await act("put", "minutes", { markdown: state.draft })) {
      state.draft = null;
      redraw();
    }
  };
  return h(
    "article",
    { class: "card minutes-doc" },
    text,
    h(
      "div",
      { class: "actions" },
      h("button", { type: "button", class: "secondary", onClick: cancel }, t("ui.common.cancel")),
      h("button", { type: "button", class: "primary", onClick: save }, t("ui.common.save")),
    ),
  );
}
