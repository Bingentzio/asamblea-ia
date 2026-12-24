// Create or edit a project. In sight, what every project needs: name, what it is
// about and the folders read. Folded under "More options": priorities, ignored
// files and extra profiles; open when editing a project that uses any of them.
// When editing, folded at the end: archive the project, or delete it by typing
// its name. Neither touches the folders it reads.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { app, reloadProjects } from "../app.js";
import { t } from "../texts.js";

const PACKS = ["warehouse", "games"];

const lines = (text) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

const usesMoreOptions = (project) =>
  Boolean(project?.priorities || project?.ignore_patterns?.length || project?.packs?.length);

/** project = null creates a new one. onSaved receives the saved project. */
export function openProjectDialog(project, onSaved) {
  const fields = {
    name: h("input", {
      type: "text",
      required: true,
      value: project?.name ?? "",
      placeholder: t("ui.edit_project.name_placeholder"),
    }),
    context: h("textarea", { rows: 3, placeholder: t("ui.edit_project.context_placeholder") }),
    priorities: h("textarea", { rows: 2, placeholder: t("ui.edit_project.priorities_placeholder") }),
    folders: h("textarea", {
      rows: 2,
      spellcheck: "false",
      class: "mono",
      placeholder: t("ui.edit_project.folders_placeholder"),
    }),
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
  // Libraries of the workspace, each one ticked if the project uses it (whole).
  const libraryBoxes = h("div", { class: "library-choice" }, h("small", { class: "muted" }, t("ui.common.loading")));
  let libraryInputs = null; // null until they are read: then the project's choice is not touched.
  loadLibraries();

  async function loadLibraries() {
    try {
      const [all, used] = await Promise.all([
        api.get(`/api/workspaces/${app.workspace.id}/libraries`),
        project ? api.get(`/api/projects/${project.id}/libraries`) : { chosen: [] },
      ]);
      const chosen = new Set(used.chosen.map((c) => c.library_id));
      libraryInputs = all.map((library) =>
        h("input", { type: "checkbox", value: String(library.id), checked: chosen.has(library.id) }),
      );
      libraryBoxes.replaceChildren(
        ...(all.length
          ? libraryInputs.map((box, i) => h("label", { class: "check" }, box, all[i].name))
          : [h("small", { class: "muted" }, t("ui.edit_project.no_libraries"))]),
      );
    } catch (error) {
      libraryBoxes.replaceChildren(errorBox(error));
    }
  }

  // Teams of the workspace (made in Participantes): which ones this project uses, and its usual one.
  const teamBoxes = h("div", { class: "library-choice team-choice" }, h("small", { class: "muted" }, t("ui.common.loading")));
  let teamInputs = null; // null until they are read: then the project's choice is not touched.
  loadTeams();

  async function loadTeams() {
    try {
      const [all, used] = await Promise.all([
        api.get(`/api/workspaces/${app.workspace.id}/teams`),
        project ? api.get(`/api/projects/${project.id}/teams`) : { teams: [], usual_team_id: null },
      ]);
      const chosen = new Set(used.teams.map((team) => team.id));
      teamInputs = all.map((team) => ({
        id: team.id,
        box: h("input", { type: "checkbox", checked: chosen.has(team.id) }),
        usual: h("input", { type: "radio", name: "usual-team", checked: team.id === used.usual_team_id }),
      }));
      // Choosing the usual one uses it; leaving one out cannot keep it as the usual.
      for (const row of teamInputs) {
        row.usual.addEventListener("change", () => (row.box.checked = true));
        row.box.addEventListener("change", () => {
          if (!row.box.checked) row.usual.checked = false;
        });
      }
      teamBoxes.replaceChildren(
        ...(all.length
          ? teamInputs.map((row, i) =>
              h(
                "div",
                { class: "team-choice-row" },
                h("label", { class: "check" }, row.box, all[i].name),
                h("label", { class: "check small muted" }, row.usual, t("ui.edit_project.usual_team")),
              ),
            )
          : [h("small", { class: "muted" }, t("ui.edit_project.no_teams"))]),
      );
    } catch (error) {
      teamBoxes.replaceChildren(errorBox(error));
    }
  }

  const saveTeams = (projectId) => {
    if (!teamInputs) return null;
    const used = teamInputs.filter((row) => row.box.checked);
    return api.put(`/api/projects/${projectId}/teams`, {
      team_ids: used.map((row) => row.id),
      usual_team_id: used.find((row) => row.usual.checked)?.id ?? null,
    });
  };

  const saveLibraries = (projectId) =>
    libraryInputs &&
    api.put(
      `/api/projects/${projectId}/libraries`,
      libraryInputs.filter((box) => box.checked).map((box) => ({ library_id: Number(box.value), whole: true })),
    );

  const field = (label, input, hint) =>
    h("label", { class: "field" }, h("span", {}, label), input, hint ? h("small", { class: "muted" }, hint) : null);

  // Set once the project exists: if its libraries or teams fail to save, trying again
  // updates it instead of creating another one.
  let existing = project;
  let saving = false;

  const dialog = h(
    "dialog",
    { class: "dialog" },
    h(
      "form",
      {
        method: "dialog",
        onSubmit: async (event) => {
          event.preventDefault();
          if (saving) return; // A second click while the first is still on its way.
          saving = true;
          const body = {
            name: fields.name.value.trim(),
            context: fields.context.value.trim(),
            priorities: fields.priorities.value.trim(),
            folders: lines(fields.folders.value),
            ignore_patterns: lines(fields.ignore.value),
            packs: packs.filter((box) => box.checked).map((box) => box.value),
          };
          let saved;
          try {
            saved = existing
              ? await api.put(`/api/projects/${existing.id}`, body)
              : await api.post(`/api/workspaces/${app.workspace.id}/projects`, body);
            const created = !existing;
            existing = saved;
            // It exists from now on, even if what follows fails: the menu must show it.
            if (created) reloadProjects().catch(() => {});
            await Promise.all([saveLibraries(saved.id), saveTeams(saved.id)]);
            // Saved: whatever fails afterwards (reloading the lists) shows on the screen, not
            // in a dialog that is already closed.
            dialog.close();
          } catch (error) {
            errorSlot.replaceChildren(errorBox(error));
            return;
          } finally {
            saving = false;
          }
          await onSaved(saved);
        },
      },
      h("h2", {}, project ? t("ui.edit_project.title") : t("ui.edit_project.new_title")),
      project ? null : h("p", { class: "muted" }, t("ui.edit_project.intro")),
      field(t("ui.edit_project.name"), fields.name),
      field(t("ui.edit_project.context"), fields.context, t("ui.edit_project.context_hint")),
      field(t("ui.edit_project.folders"), fields.folders, t("ui.edit_project.folders_hint")),
      h(
        "fieldset",
        { class: "field" },
        h("legend", {}, t("ui.edit_project.teams")),
        h("small", { class: "muted" }, t("ui.edit_project.teams_hint")),
        teamBoxes,
      ),
      h(
        "fieldset",
        { class: "field" },
        h("legend", {}, t("ui.edit_project.libraries")),
        h("small", { class: "muted" }, t("ui.edit_project.libraries_hint")),
        libraryBoxes,
      ),
      h(
        "details",
        { class: "more-options", open: usesMoreOptions(project) },
        h("summary", {}, t("ui.edit_project.more")),
        field(t("ui.edit_project.priorities"), fields.priorities, t("ui.edit_project.priorities_hint")),
        field(t("ui.edit_project.ignore"), fields.ignore, t("ui.edit_project.ignore_hint")),
        h(
          "fieldset",
          { class: "field" },
          h("legend", {}, t("ui.edit_project.packs")),
          h("small", { class: "muted" }, t("ui.edit_project.packs_hint")),
          packs.map((box) => h("label", { class: "check" }, box, t(`ui.edit_project.pack_${box.value}`))),
        ),
      ),
      project ? archiveOrDelete(project, () => dialog.close(), errorSlot, onSaved) : null,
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

/** Create a project, then open it. */
export function openNewProject() {
  openProjectDialog(null, async (created) => {
    await reloadProjects();
    location.hash = `#/proyecto/${created.id}`;
  });
}

/** Archive a project, or bring it back. Returns the saved project. */
export function setProjectArchived(projectId, archived) {
  return api.post(`/api/projects/${projectId}/archive`, { archived });
}

/**
 * Archive (or bring back) the project; or delete it, with everything the app keeps
 * about it, once its exact name is typed. close() closes the dialog.
 */
function archiveOrDelete(project, close, errorSlot, onSaved) {
  const attempt = async (action) => {
    try {
      await action();
    } catch (error) {
      errorSlot.replaceChildren(errorBox(error));
    }
  };
  const archive = h(
    "button",
    {
      type: "button",
      class: "secondary",
      onClick: () =>
        attempt(async () => {
          const saved = await setProjectArchived(project.id, !project.archived);
          close();
          await onSaved(saved);
        }),
    },
    project.archived ? t("ui.edit_project.unarchive") : t("ui.edit_project.archive"),
  );
  const typed = h("input", {
    type: "text",
    autocomplete: "off",
    "aria-label": t("ui.edit_project.delete_type", { name: project.name }),
    onInput: () => {
      remove.disabled = typed.value.trim() !== project.name;
    },
  });
  const remove = h(
    "button",
    {
      type: "button",
      class: "danger",
      disabled: true,
      onClick: () =>
        attempt(async () => {
          await api.delete(`/api/projects/${project.id}`, { name: typed.value.trim() });
          close();
          await reloadProjects();
          location.hash = "#/";
        }),
    },
    t("ui.edit_project.delete"),
  );
  return h(
    "details",
    { class: "more-options" },
    h("summary", {}, t("ui.edit_project.archive_or_delete")),
    h(
      "div",
      { class: "archive-block" },
      h("p", { class: "small muted" }, t("ui.edit_project.archive_hint")),
      archive,
    ),
    h(
      "div",
      { class: "delete-block" },
      h("strong", {}, t("ui.edit_project.delete")),
      h("p", { class: "small" }, t("ui.edit_project.delete_hint")),
      h(
        "label",
        { class: "field" },
        h("span", { class: "small" }, t("ui.edit_project.delete_type", { name: project.name })),
        h("span", { class: "delete-row" }, typed, remove),
      ),
    ),
  );
}
