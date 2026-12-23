// Project screen. One main action: "¿Qué llevas a la asamblea?" (convene).
//
// The form lives in `form`. Each change asks the server for a new estimate
// (calls, tokens, missing viewpoints); then the screen is drawn again. The files
// are listed once, and the page keeps which ones are ticked.
import { api } from "../../api.js";
import { h } from "../../dom.js";
import { app, reloadProjects } from "../../app.js";
import { createScreen } from "../../screen.js";
import { t } from "../../texts.js";
import { openPicker } from "../picker.js";
import { openNewProject, openProjectDialog, setProjectArchived } from "../project-dialog.js";
import { conveneForm } from "./convene-form.js";
import { buildTree, filesBlock, firstChoice, fitting, keptChoice } from "./files.js";
import { libraryBlock } from "./library-block.js";
import { recentReviews } from "./side.js";

// Sensible first choice of speakers per review type; the person changes it at will.
const DEFAULT_SPEAKERS = {
  validate_decision: ["tech-lead", "architect", "costs", "future-maintainer", "devils-advocate"],
  code_review: ["senior-developer", "security", "qa", "future-maintainer", "devils-advocate"],
  propose_changes: ["product-manager", "senior-developer", "operations", "end-user", "devils-advocate"],
  assess_idea: ["product-manager", "end-user", "costs", "devils-advocate"],
  explore_options: ["alternatives", "architect", "senior-developer", "end-user", "costs"],
};

export function showProject(main, projectId) {
  const screen = createScreen(main);
  const state = {
    project: null,
    profiles: [],
    reviews: [],
    connections: [],
    account: null, // Who is signed in on the chosen connection: { loading | data | error }.
    files: [], // Every file that could be sent: { path, size }.
    tree: buildTree([]),
    defaultBudget: 0, // Characters sent whole unless the person chooses otherwise.
    budgetBounds: { min: 0, max: 0 }, // What the person may choose between.
    filesError: null,
    filesLoaded: false, // After the first load, reloading keeps what the person ticked.
    folderOpen: new Map(), // Folders the person opened or closed.
    fileQuery: "",
    filesScroll: 0,
    preview: null, // Estimated calls and missing viewpoints.
    previewAsked: 0, // Quick changes send several estimates; only the latest answer counts.
    error: null,
    sending: false,
    optionsOpen: false,
    speakersTouched: false, // Once the person picks speakers, the defaults no longer apply.
    reviewList: "latest", // Which reviews the side lists: latest, all or archived.
    reviewQuery: "", // The filter typed over the full list.
  };
  const form = {
    review_type: "code_review",
    question: "",
    agenda: [{ title: "", description: "" }],
    speaker_ids: [],
    rounds: 2,
    pause_between_rounds: true,
    deep_reading: true, // One reader reads everything first; the person then decides.
    close_early: true, // Go to the vote as soon as nothing is left to debate.
    max_calls: "",
    hours_available: "", // Hours of work the person has; the app says when the plan goes over.
    connection_id: null,
    selected: new Set(), // Paths of the files ticked.
    budget: 0, // Characters sent whole in each initial report (advanced option).
    excludedDocuments: new Set(), // Library documents unticked for this review.
  };

  // What the pieces of the screen may read and do.
  const ctx = {
    state,
    form,
    redraw: render,
    changed,
    convene,
    choosePeople,
    /** Speakers can open files (Claude Code): what does not fit whole is not left out. */
    readsFiles: () => Boolean(chosenConnection()?.reads_files),
    setReviewType(type) {
      form.review_type = type;
      if (!state.speakersTouched) pickDefaultSpeakers();
      changed();
    },
    setConnection(id) {
      form.connection_id = id;
      loadAccount();
      changed();
    },
    chooseSpeakers(ids) {
      form.speaker_ids = ids;
      state.speakersTouched = true;
      changed();
    },
    /** Fill the type, question and agenda from a saved template. */
    useTemplate(template) {
      form.question = template.question;
      form.agenda = template.agenda.length
        ? template.agenda.map((i) => ({ title: i.title, description: i.description }))
        : [{ title: "", description: "" }];
      state.templateNote = null;
      ctx.setReviewType(template.review_type);
    },
    async saveTemplate() {
      const name = prompt(t("ui.templates.name_prompt"));
      if (!name?.trim()) return;
      try {
        await api.post(`/api/workspaces/${app.workspace.id}/templates`, {
          name,
          review_type: form.review_type,
          question: form.question,
          agenda: form.agenda,
        });
        await loadTemplates();
        state.templateNote = { text: t("ui.templates.saved", { name: name.trim() }) };
      } catch (error) {
        state.templateNote = { error };
      }
      render();
    },
    async removeTemplate(template) {
      if (!confirm(t("ui.templates.remove_confirm", { name: template.name }))) return;
      try {
        await api.delete(`/api/templates/${template.id}`);
        await loadTemplates();
        state.templateNote = null;
      } catch (error) {
        state.templateNote = { error };
      }
      render();
    },
    /** Convene a team: its members who fit this project (a pack may leave some out). */
    useTeam(team) {
      const here = new Set(state.profiles.map((p) => p.id));
      ctx.chooseSpeakers(team.profile_ids.filter((id) => here.has(id)));
    },
  };

  load();
  return () => screen.close();

  // --- data ---------------------------------------------------------------------------

  async function load() {
    try {
      const [project, profiles, reviews, connections] = await Promise.all([
        api.get(`/api/projects/${projectId}`),
        api.get(`/api/profiles?project_id=${projectId}`),
        api.get(`/api/projects/${projectId}/reviews`),
        api.get(`/api/workspaces/${app.workspace.id}/connections`),
      ]);
      Object.assign(state, { project, profiles, reviews, connections, error: null });
      if (!connections.some((c) => c.id === form.connection_id)) {
        form.connection_id = project.default_connection_id ?? connections[0]?.id ?? null;
      }
      loadAccount();
      await loadTeams();
      if (!state.speakersTouched) pickDefaultSpeakers();
      await Promise.all([loadFiles(), loadLibraryDocuments(), loadTemplates()]);
      await refreshPreview();
    } catch (error) {
      state.error = error;
    }
    render();
  }

  function pickDefaultSpeakers() {
    // The project's usual team, if it has one; else the usual ones for the kind of review.
    const usual = state.teams?.teams.find((team) => team.id === state.teams.usual_team_id);
    const here = new Set(state.profiles.map((p) => p.id));
    const fromTeam = usual?.profile_ids.filter((id) => here.has(id)) ?? [];
    if (fromTeam.length) {
      form.speaker_ids = fromTeam;
      return;
    }
    // A built-in profile the person changed is there as its copy.
    const current = (id) => state.profiles.find((p) => p.id === id || p.stands_for === id)?.id;
    form.speaker_ids = DEFAULT_SPEAKERS[form.review_type].map(current).filter(Boolean);
  }

  async function loadTemplates() {
    try {
      state.templates = await api.get(`/api/workspaces/${app.workspace.id}/templates`);
    } catch {
      state.templates = []; // never stops the project screen
    }
  }

  async function loadTeams() {
    try {
      state.teams = await api.get(`/api/projects/${projectId}/teams`);
    } catch {
      state.teams = { teams: [], usual_team_id: null }; // never stops the project screen
    }
  }

  // Documents of the project's libraries; the person can untick some for this review.
  async function loadLibraryDocuments() {
    try {
      state.libraryDocuments = (await api.get(`/api/projects/${projectId}/libraries`)).documents;
    } catch {
      state.libraryDocuments = []; // never stops the project screen
    }
  }

  async function loadFiles() {
    try {
      const { files, budget, min_budget, max_budget } = await api.get(`/api/projects/${projectId}/files`);
      const firstTime = !state.filesLoaded;
      const filesBefore = state.files;
      Object.assign(state, { files, defaultBudget: budget, tree: buildTree(files), filesError: null, filesLoaded: true });
      state.budgetBounds = { min: min_budget, max: max_budget };
      if (!form.budget) form.budget = budget;
      // The first time, a sensible choice; after editing the project, the person's ticks stay.
      form.selected = firstTime
        ? firstChoice(files, form.budget)
        : keptChoice(filesBefore, files, form.selected, form.budget);
    } catch (error) {
      Object.assign(state, { files: [], tree: buildTree([]), filesError: error });
    }
  }

  async function refreshPreview() {
    const asked = ++state.previewAsked;
    const preview = await api.post("/api/reviews/preview", {
      review_type: form.review_type,
      speaker_ids: shownSpeakers(),
      rounds: form.rounds,
      deep_reading: form.deep_reading,
      files: fitting(state.files, form.selected, form.budget).sent.map(({ path, size }) => ({ path, size })),
      connection_id: form.connection_id,
      project_id: projectId,
    });
    if (asked === state.previewAsked) state.preview = preview;
  }

  /** Before launching, who is signed in on the chosen connection (Claude Code only). */
  async function loadAccount() {
    const connection = chosenConnection();
    state.account = null;
    if (connection?.kind !== "claude_code") return;
    const id = connection.id;
    state.account = { loading: true };
    try {
      const data = await api.get(`/api/connections/${id}/account`);
      if (form.connection_id === id) state.account = { data };
    } catch (error) {
      if (form.connection_id === id) state.account = { error };
    }
    render();
  }

  function chosenConnection() {
    return state.connections.find((c) => c.id === form.connection_id) ?? null;
  }

  /** After any change to the form. A failed estimate shows as one error, not one per change. */
  async function changed() {
    const asked = state.previewAsked + 1;
    try {
      await refreshPreview();
      state.error = null;
    } catch (error) {
      if (asked !== state.previewAsked) return; // A newer estimate is on its way.
      state.error = error;
    }
    render();
  }

  // --- actions ---------------------------------------------------------------------------

  async function convene() {
    const question = form.question.trim();
    if (!question) {
      state.error = new Error(t("ui.project.write_question"));
      render();
      return;
    }
    state.sending = true;
    render();
    try {
      const view = await api.post("/api/reviews", convocation(question));
      location.hash = `#/revision/${view.id}`;
    } catch (error) {
      state.error = error;
      state.sending = false;
      render();
    }
  }

  /** Only who the form shows: someone chosen from a pack the project no longer has is not convened unseen. */
  function shownSpeakers() {
    if (!state.profiles) return form.speaker_ids;
    return form.speaker_ids.filter((id) => state.profiles.some((p) => p.id === id));
  }

  function convocation(question) {
    // The decision of each item is written, and shown, only when validating: one typed
    // before changing the type does not travel hidden.
    const described = form.review_type === "validate_decision";
    // Blank items are dropped; with none left, the question itself is the only item.
    let agenda = form.agenda
      .map((item) => ({ title: item.title.trim(), description: described ? item.description.trim() : "" }))
      .filter((item) => item.title || item.description);
    if (!agenda.length) agenda = [{ title: "", description: "" }];
    agenda = agenda.map((item) => ({ ...item, title: item.title || question.slice(0, 160) }));
    const maxCalls = Number.parseInt(form.max_calls, 10);
    return {
      project_id: projectId,
      question,
      review_type: form.review_type,
      agenda,
      speaker_ids: shownSpeakers(),
      connection_id: form.connection_id,
      rounds: form.rounds,
      pause_between_rounds: form.pause_between_rounds,
      deep_reading: form.deep_reading,
      close_early: form.close_early,
      max_calls: maxCalls > 0 ? maxCalls : null,
      hours_available: Number.parseFloat(form.hours_available) > 0 ? Number.parseFloat(form.hours_available) : null,
      context_budget: form.budget,
      // In the order they are listed, which is the order they are sent in.
      included_paths: state.files.filter((f) => form.selected.has(f.path)).map((f) => f.path),
      excluded_documents: [...form.excludedDocuments],
    };
  }

  /** highlightTags: viewpoints that are missing, marked in the catalogue. */
  function choosePeople(highlightTags = []) {
    openPicker({
      profiles: state.profiles,
      selected: form.speaker_ids,
      max: state.preview?.max_speakers ?? 8,
      highlightTags,
      onDone: ctx.chooseSpeakers,
    });
  }

  async function unarchive() {
    try {
      await setProjectArchived(projectId, false);
      await reloadProjects();
      await load();
    } catch (error) {
      state.error = error;
      render();
    }
  }

  function editProject() {
    openProjectDialog(state.project, async () => {
      await reloadProjects();
      load();
    });
  }

  // --- the screen ---------------------------------------------------------------------------

  function render() {
    const { project } = state;
    if (!project) {
      screen.drawWaiting(state.error, load);
      return;
    }
    screen.draw(
      h(
        "header",
        { class: "page-header project-header" },
        h(
          "div",
          { class: "grow" },
          h("h1", {}, project.name, project.archived ? h("span", { class: "badge archived" }, t("ui.project.archived_badge")) : null),
          project.context ? h("p", { class: "muted project-context", title: project.context }, project.context) : null,
        ),
        h(
          "div",
          { class: "actions" },
          projectSwitcher(project),
          h("button", { type: "button", class: "secondary", onClick: editProject }, t("ui.project.edit")),
        ),
      ),
      project.archived
        ? h(
            "p",
            { class: "notice" },
            h("span", {}, t("ui.project.archived_banner")),
            h("button", { type: "button", class: "link", onClick: unarchive }, t("ui.project.unarchive")),
          )
        : null,
      h(
        "div",
        { class: "columns" },
        conveneForm(ctx),
        h("aside", { class: "side" }, filesBlock(ctx), libraryBlock(ctx), recentReviews(ctx)),
      ),
    );
    keepFilesPlace();
  }

  /** A redraw replaces the file list: keep its scroll. (The focus is kept by screen.js.) */
  function keepFilesPlace() {
    const box = main.querySelector(".tree-box");
    if (box) box.scrollTop = state.filesScroll;
  }
}

/**
 * On narrow screens the menu has no room for the projects: this list takes its
 * place, with a way to create one. Hidden on wide screens.
 */
/** Another project, on a narrow screen where the menu hides the list. `to` is where it leads. */
export function projectSwitcher(current, to = (id) => `#/proyecto/${id}`) {
  const NEW = "new";
  const shown = app.projects.filter((p) => !p.archived || p.id === current.id);
  return h(
    "select",
    {
      class: "narrow-only project-switcher",
      "aria-label": t("ui.menu.my_projects"),
      onChange: (event) => {
        if (event.target.value === NEW) {
          event.target.value = String(current.id);
          openNewProject();
        } else location.hash = to(event.target.value);
      },
    },
    shown.map((p) => h("option", { value: p.id, selected: p.id === current.id }, p.name)),
    h("option", { value: NEW }, t("ui.menu.new_project")),
  );
}
