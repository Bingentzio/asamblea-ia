// Choose who debates: the catalogue of profiles, filtered by category.
import { avatar, modelName } from "../components.js";
import { h, mount } from "../dom.js";
import { t } from "../texts.js";

/**
 * profiles: profiles available in the project. selected: ids already chosen.
 * onDone receives the new list of ids, in the order they were picked.
 */
export function openPicker({ profiles, selected, max, highlightTags = [], onDone }) {
  const chosen = [...selected];
  let category = "all";
  const categories = ["all", ...new Set(profiles.map((p) => p.category))];
  const body = h("div", { class: "picker" });
  const counter = h("span", { class: "muted" });
  // Beside the "Done" button, so showing it does not change the size of the window.
  const warning = h("span", { class: "notice warning", hidden: true }, t("ui.picker.limit_reached", { max }));

  function toggle(id) {
    const index = chosen.indexOf(id);
    if (index >= 0) chosen.splice(index, 1);
    else if (chosen.length < max) chosen.push(id);
    else {
      warning.hidden = false;
      return;
    }
    warning.hidden = true;
    render();
  }

  function render() {
    counter.textContent = t("ui.picker.selected", { count: chosen.length });
    mount(
      body,
      h(
        "div",
        { class: "chips", role: "group", "aria-label": t("ui.picker.title") },
        categories.map((key) =>
          h(
            "button",
            {
              type: "button",
              class: "chip",
              "aria-pressed": String(category === key),
              onClick: () => {
                category = key;
                render();
              },
            },
            key === "all" ? t("ui.picker.all") : t(`categories.${key}`),
          ),
        ),
      ),
      h(
        "ul",
        { class: "profile-list" },
        profiles
          .filter((p) => category === "all" || p.category === category)
          .map((profile) => {
            const on = chosen.includes(profile.id);
            const helps = profile.tags.some((tag) => highlightTags.includes(tag));
            return h(
              "li",
              {},
              h(
                "button",
                {
                  type: "button",
                  class: `profile-option${on ? " on" : ""}${helps ? " helps" : ""}`,
                  "aria-pressed": String(on),
                  // The description is cut to two lines so every card is the same size.
                  title: profile.role,
                  onClick: () => toggle(profile.id),
                },
                avatar(profile, { size: 44 }),
                h(
                  "span",
                  {},
                  h("strong", {}, profile.title ? `${profile.name} · ${profile.title}` : profile.name),
                  h("span", { class: "small muted" }, profile.role),
                  h("span", { class: "small muted" }, t("ui.person.model"), " ", modelName(profile.model)),
                ),
              ),
            );
          }),
      ),
    );
  }

  const dialog = h(
    "dialog",
    { class: "dialog wide fixed" },
    h("h2", {}, t("ui.picker.title")),
    body,
    h(
      "div",
      { class: "actions" },
      warning,
      counter,
      h(
        "button",
        {
          type: "button",
          class: "primary",
          onClick: () => {
            dialog.close();
            onDone(chosen);
          },
        },
        t("ui.picker.done"),
      ),
    ),
  );
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  render();
  dialog.showModal();
}
