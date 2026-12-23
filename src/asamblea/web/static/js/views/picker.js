// Choose who debates: the same cards as in Participants, in alphabetical order, filtered by
// category and searched by name or role.
import { byName, filterCards, profileCard, profileSearch } from "../components.js";
import { h, mount } from "../dom.js";
import { t, tn } from "../texts.js";

/**
 * profiles: profiles available in the project. selected: ids already chosen.
 * onDone receives the new list of ids, in the order they were picked.
 */
export function openPicker({ profiles, selected, max, highlightTags = [], onDone }) {
  const chosen = [...selected];
  const sorted = [...profiles].sort(byName);
  let category = "all";
  let query = "";
  const categories = ["all", ...new Set(profiles.map((p) => p.category))];
  const body = h("div", { class: "picker" });
  const counter = h("span", { class: "muted" });
  // Beside the "Done" button, so showing it does not change the size of the window.
  const warning = h("span", { class: "notice warning", hidden: true }, t("ui.picker.limit_reached", { max }));
  const empty = h("p", { class: "muted", hidden: true }, t("ui.picker.nobody_found"));
  let list = null;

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
    // The cards are drawn again: keep the keyboard on the one just chosen.
    body.querySelector(`li[data-id="${CSS.escape(id)}"] button`)?.focus();
  }

  function search(value) {
    query = value;
    empty.hidden = filterCards(list, query) > 0;
  }

  function render() {
    counter.textContent = tn("ui.picker.selected", chosen.length, { count: chosen.length });
    list = h(
      "ul",
      { class: "catalogue" },
      sorted
        .filter((p) => category === "all" || p.category === category)
        .map((p) =>
          profileCard(p, {
            on: chosen.includes(p.id),
            helps: p.tags.some((tag) => highlightTags.includes(tag)),
            onClick: () => toggle(p.id),
          }),
        ),
    );
    mount(
      body,
      h(
        "div",
        { class: "picker-filters" },
        profileSearch(query, search),
        h(
          "div",
          { class: "chips compact-chips", role: "group", "aria-label": t("ui.picker.title") },
          categories.map((key) =>
            h(
              "button",
              {
                type: "button",
                class: "chip",
                "aria-pressed": String(category === key),
                "data-category": key,
                onClick: () => {
                  category = key;
                  render();
                  body.querySelector(`[data-category="${CSS.escape(key)}"]`)?.focus();
                },
              },
              key === "all" ? t("ui.picker.all") : t(`categories.${key}`),
            ),
          ),
        ),
      ),
      list,
      empty,
    );
    search(query);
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
