// Project screen. One main action: "¿Qué llevas a la asamblea?" (convene).
//
// The form lives in `form`. Each change asks the server for a new estimate
// (calls, missing viewpoints) and, if files were ticked or unticked, for what
// will be sent. Then the screen is drawn again.
import { api } from "../../api.js";
import { h } from "../../dom.js";
import { app, reloadProjects } from "../../main.js";
import { createScreen } from "../../screen.js";
import { t } from "../../texts.js";
import { openPicker } from "../picker.js";
import { openProjectDialog } from "../project-dialog.js";
import { conveneForm } from "./convene-form.js";
import { contextBlock, recentReviews } from "./side.js";

// Sensible first choice of speakers per review type; the person changes it at will.
const DEFAULT_SPEAKERS = {
  validate_decision: ["tech-lead", "architect", "costs", "future-maintainer", "devils-advocate"],
  code_review: ["senior-developer", "security", "qa", "future-maintainer", "devils-advocate"],
  propose_changes: ["product-manager", "senior-developer", "operations", "end-user", "devils-advocate"],
  assess_idea: ["product-manager", "end-user", "costs", "devils-advocate"],
};

export function showProject(main, projectId) {
  const screen = createScreen(main);
  const state = {
    project: null,
    profiles: [],
    reviews: [],
    connections: [],
    account: null, // Who is signed in on the chosen connection: { loading | data | error }.
    context: { included: [], left_out: [] }, // What would be sent now.
    preview: null, // Estimated calls and missing viewpoints.
    error: null,
    sending: false,
    optionsOpen: false,
    speakersTouched: false, // Once the person picks speakers, the defaults no longer apply.
  };
  const form = {
    review_type: "code_review",
    question: "",
    agenda: [{ title: "", description: "" }],
    speaker_ids: [],
    rounds: 2,
    pause_between_rounds: true,
    max_calls: "",
    connection_id: null,
    excluded: new Set(), // Files the person unticked.
  };

  // What the pieces of the screen may read and do.
  const ctx = {
    state,
    form,
    redraw: render,
    changed,
    convene,
    choosePeople,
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
      if (!state.speakersTouched) pickDefaultSpeakers();
      await refreshContext();
      await refreshPreview();
    } catch (error) {
      state.error = error;
    }
    render();
  }

  function pickDefaultSpeakers() {
    const available = new Set(state.profiles.map((p) => p.id));
    form.speaker_ids = DEFAULT_SPEAKERS[form.review_type].filter((id) => available.has(id));
  }

  async function refreshContext() {
    const query = new URLSearchParams([...form.excluded].map((path) => ["excluded", path]));
    try {
      state.context = await api.get(`/api/projects/${projectId}/context?${query}`);
    } catch (error) {
      state.context = { included: [], left_out: [], error };
    }
  }

  async function refreshPreview() {
    state.preview = await api.post("/api/reviews/preview", {
      review_type: form.review_type,
      speaker_ids: form.speaker_ids,
      rounds: form.rounds,
      context_chars: state.context.included.reduce((sum, file) => sum + file.size, 0),
      connection_id: form.connection_id,
    });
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
  async function changed({ context = false } = {}) {
    try {
      if (context) await refreshContext();
      await refreshPreview();
      state.error = null;
    } catch (error) {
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

  function convocation(question) {
    // Blank items are dropped; with none left, the question itself is the only item.
    let agenda = form.agenda
      .map((item) => ({ title: item.title.trim(), description: item.description.trim() }))
      .filter((item) => item.title || item.description);
    if (!agenda.length) agenda = [{ title: "", description: "" }];
    agenda = agenda.map((item) => ({ ...item, title: item.title || question.slice(0, 160) }));
    const maxCalls = Number.parseInt(form.max_calls, 10);
    return {
      project_id: projectId,
      question,
      review_type: form.review_type,
      agenda,
      speaker_ids: form.speaker_ids,
      connection_id: form.connection_id,
      rounds: form.rounds,
      pause_between_rounds: form.pause_between_rounds,
      max_calls: maxCalls > 0 ? maxCalls : null,
      excluded_paths: [...form.excluded],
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
        { class: "page-header" },
        h("div", {}, h("div", { class: "strong" }, project.name), h("div", { class: "muted" }, project.context)),
        h("button", { type: "button", class: "secondary", onClick: editProject }, t("ui.project.edit")),
      ),
      h(
        "div",
        { class: "columns" },
        conveneForm(ctx),
        h("aside", { class: "side" }, contextBlock(ctx), recentReviews(state.reviews)),
      ),
    );
  }
}
