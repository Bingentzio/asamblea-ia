// The minutes themselves, as Markdown, and the box to correct the draft.
import { h } from "../../dom.js";
import { renderMarkdown } from "../../markdown.js";
import { t } from "../../texts.js";

export function minutesDocument(ctx, approved) {
  return ctx.state.draft === null ? reading(ctx, approved) : correcting(ctx);
}

function reading({ state, redraw }, approved) {
  const { minutes } = state;
  return h(
    "article",
    { class: "card minutes-doc" },
    minutes.is_edited ? h("p", { class: "small muted" }, t("ui.minutes.edited_note")) : null,
    renderMarkdown(minutes.markdown),
    approved
      ? null
      : h(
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
