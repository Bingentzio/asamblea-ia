// Archive or delete a review, from the room and from the minutes.
//
// Archiving only hides it from the project's list, and is undone with one click.
// Deleting is for reviews without approved minutes (tests, stopped ones, drafts),
// never while they run; approved minutes can only be archived.
import { api } from "../api.js";
import { h } from "../dom.js";
import { t } from "../texts.js";

/**
 * view: the review as the server draws it. onChanged(view) receives the review
 * after archiving; onError(error) shows what went wrong.
 */
export function reviewActions(view, { onChanged, onError }) {
  const archive = h(
    "button",
    {
      type: "button",
      class: "link",
      onClick: async () => {
        try {
          onChanged(await api.post(`/api/reviews/${view.id}/archive`, { archived: !view.archived }));
        } catch (error) {
          onError(error);
        }
      },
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
          onClick: async () => {
            if (!confirm(t("ui.review_actions.delete_confirm"))) return;
            try {
              await api.delete(`/api/reviews/${view.id}`);
              location.hash = `#/proyecto/${view.project_id}`;
            } catch (error) {
              onError(error);
            }
          },
        },
        t("ui.review_actions.delete"),
      )
    : null;
  const badge = view.archived ? h("span", { class: "badge archived" }, t("ui.review_actions.archived")) : null;
  return [badge, archive, remove];
}
