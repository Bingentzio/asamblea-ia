// Create or edit a project: name, context, folders, ignored files and packs.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { app } from "../main.js";
import { t } from "../texts.js";

const PACKS = ["warehouse", "games"];

const lines = (text) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/** project = null creates a new one. onSaved receives the saved project. */
export function openProjectDialog(project, onSaved) {
  const fields = {
    name: h("input", { type: "text", required: true, value: project?.name ?? "" }),
    context: h("textarea", { rows: 3 }),
    priorities: h("textarea", { rows: 2 }),
    folders: h("textarea", { rows: 3, spellcheck: "false", class: "mono" }),
    ignore: h("textarea", { rows: 2, spellcheck: "false", class: "mono" }),
  };
  fields.context.value = project?.context ?? "";
  fields.priorities.value = project?.priorities ?? "";
  fields.folders.value = (project?.folders ?? []).join("\n");
  fields.ignore.value = (project?.ignore_patterns ?? []).join("\n");
  const packs = PACKS.map((pack) =>
    h("input", { type: "checkbox", value: pack, checked: project?.packs?.includes(pack) }),
  );
  const errorSlot = h("div");

  const field = (label, input, hint) =>
    h("label", { class: "field" }, h("span", {}, label), input, hint ? h("small", { class: "muted" }, hint) : null);

  const dialog = h(
    "dialog",
    { class: "dialog" },
    h(
      "form",
      {
        method: "dialog",
        onSubmit: async (event) => {
          event.preventDefault();
          const body = {
            name: fields.name.value.trim(),
            context: fields.context.value.trim(),
            priorities: fields.priorities.value.trim(),
            folders: lines(fields.folders.value),
            ignore_patterns: lines(fields.ignore.value),
            packs: packs.filter((box) => box.checked).map((box) => box.value),
          };
          try {
            const saved = project
              ? await api.put(`/api/projects/${project.id}`, body)
              : await api.post(`/api/workspaces/${app.workspace.id}/projects`, body);
            dialog.close();
            onSaved(saved);
          } catch (error) {
            errorSlot.replaceChildren(errorBox(error));
          }
        },
      },
      h("h2", {}, project ? t("ui.edit_project.title") : t("ui.edit_project.new_title")),
      field(t("ui.edit_project.name"), fields.name),
      field(t("ui.edit_project.context"), fields.context, t("ui.edit_project.context_hint")),
      field(t("ui.edit_project.priorities"), fields.priorities, t("ui.edit_project.priorities_hint")),
      field(t("ui.edit_project.folders"), fields.folders, t("ui.edit_project.folders_hint")),
      field(t("ui.edit_project.ignore"), fields.ignore, t("ui.edit_project.ignore_hint")),
      h(
        "fieldset",
        { class: "field" },
        h("legend", {}, t("ui.edit_project.packs")),
        packs.map((box) => h("label", { class: "check" }, box, t(`packs.${box.value}`))),
      ),
      errorSlot,
      h(
        "div",
        { class: "actions" },
        h("button", { type: "button", class: "secondary", onClick: () => dialog.close() }, t("ui.common.cancel")),
        h("button", { type: "submit", class: "primary" }, t("ui.common.save")),
      ),
    ),
  );
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  fields.name.focus();
}
