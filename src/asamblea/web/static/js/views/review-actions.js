// Archive or delete a review, from the room and from the minutes.
//
// Archiving only hides it from the project's list, and is undone with one click.
// Deleting is for reviews without approved minutes (tests, stopped ones, drafts),
// never while they run; approved minutes can only be archived.
import { api } from "../api.js";
import { h } from "../dom.js";
import { t } from "../texts.js";

/**
 * state: the screen's state, with `view` (the review as the server draws it) and
 * `actionError`; render draws the screen again. Both the room and the minutes have them.
 */
const LEFT = Symbol("left the screen");

export function reviewActions(state, render) {
  const { view } = state;
  const attempt = async (action) => {
    state.actionError = null;
    try {
      if ((await action()) === LEFT) return; // Another screen is coming: nothing to draw here.
    } catch (error) {
      state.actionError = error;
    }
    render();
  };
  const archive = h(
    "button",
    {
      type: "button",
      class: "link",
      onClick: () =>
        attempt(async () => {
          state.view = await api.post(`/api/reviews/${view.id}/archive`, { archived: !view.archived });
        }),
    },
    view.archived ? t("ui.review_actions.unarchive") : t("ui.review_actions.archive"),
  );
  const deletable = view.status !== "approved" && !view.is_running;
  const remove = deletable
    ? h(
        "button",
        {
          type: "button",
          class: "link danger-text",
          onClick: () => {
            if (!confirm(t("ui.review_actions.delete_confirm"))) return;
            attempt(async () => {
              await api.delete(`/api/reviews/${view.id}`);
              location.hash = `#/proyecto/${view.project_id}`;
              return LEFT;
            });
          },
        },
        t("ui.review_actions.delete"),
      )
    : null;
  const badge = view.archived ? h("span", { class: "badge archived" }, t("ui.review_actions.archived")) : null;
  return [badge, archive, remove];
}
