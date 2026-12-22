// Project screen. One main action: "¿Qué llevas a la asamblea?" (convene).
import { api } from "../api.js";
import { avatar, errorBox } from "../components.js";
import { h, mount } from "../dom.js";
import { reloadProjects } from "../main.js";
import { t } from "../texts.js";
import { openPicker } from "./picker.js";
import { openProjectDialog } from "./project-dialog.js";

const REVIEW_TYPES = ["validate_decision", "code_review", "propose_changes", "assess_idea"];
const MAX_ITEMS = 3;

// Sensible first choice of speakers per review type; the person changes it at will.
const DEFAULT_SPEAKERS = {
  validate_decision: ["tech-lead", "architect", "costs", "future-maintainer", "devils-advocate"],
  code_review: ["senior-developer", "security", "qa", "future-maintainer", "devils-advocate"],
  propose_changes: ["product-manager", "senior-developer", "operations", "end-user", "devils-advocate"],
  assess_idea: ["product-manager", "end-user", "costs", "devils-advocate"],
};

const STATUS_COLOUR = { approved: "support", minutes_draft: "qualify", interrupted: "rebut" };
const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };

export function showProject(main, projectId) {
  const state = {
    project: null,
    profiles: [],
    reviews: [],
    context: { included: [], left_out: [] },
    preview: null,
    error: null,
    sending: false,
    optionsOpen: false,
    speakersTouched: false,
    form: {
      review_type: "code_review",
      question: "",
      agenda: [{ title: "", description: "" }],
      speaker_ids: [],
      rounds: 2,
      pause_between_rounds: true,
      max_calls: "",
      excluded: new Set(),
    },
  };
  const form = state.form;
  let alive = true; // False once the person leaves: late answers must not draw this screen.

  load();
  return () => {
    alive = false;
  };

  async function load() {
    try {
      const [project, profiles, reviews] = await Promise.all([
        api.get(`/api/projects/${projectId}`),
        api.get(`/api/profiles?project_id=${projectId}`),
        api.get(`/api/projects/${projectId}/reviews`),
      ]);
      Object.assign(state, { project, profiles, reviews, error: null });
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
    const query = [...form.excluded].map((path) => `excluded=${encodeURIComponent(path)}`).join("&");
    try {
      state.context = await api.get(`/api/projects/${projectId}/context${query ? `?${query}` : ""}`);
    } catch (error) {
      state.context = { included: [], left_out: [], error };
    }
  }

  async function refreshPreview() {
    state.preview = await api.post("/api/reviews/preview", {
      review_type: form.review_type,
      speaker_ids: form.speaker_ids,
      rounds: form.rounds,
    });
  }

  async function changed({ context = false } = {}) {
    // The form always redraws; a failed estimate shows as one error, not one per change.
    try {
      if (context) await refreshContext();
      await refreshPreview();
      state.error = null;
    } catch (error) {
      state.error = error;
    }
    render();
  }

  async function convene() {
    const question = form.question.trim();
    if (!question) {
      state.error = new Error(t("ui.project.write_question"));
      render();
      return;
    }
    // With a single untitled item, the question itself is the item.
    // Blank items are dropped; with none left, the question itself is the only item.
    let agenda = form.agenda
      .map((item) => ({ title: item.title.trim(), description: item.description.trim() }))
      .filter((item) => item.title || item.description);
    if (!agenda.length) agenda = [{ title: "", description: "" }];
    agenda = agenda.map((item) => ({ ...item, title: item.title || question.slice(0, 160) }));
    const maxCalls = Number.parseInt(form.max_calls, 10);
    state.sending = true;
    render();
    try {
      const view = await api.post("/api/reviews", {
        project_id: projectId,
        question,
        review_type: form.review_type,
        agenda,
        speaker_ids: form.speaker_ids,
        connection_id: state.project.default_connection_id,
        rounds: form.rounds,
        pause_between_rounds: form.pause_between_rounds,
        max_calls: Number.isFinite(maxCalls) && maxCalls > 0 ? maxCalls : null,
        excluded_paths: [...form.excluded],
      });
      location.hash = `#/revision/${view.id}`;
    } catch (error) {
      state.error = error;
      state.sending = false;
      render();
    }
  }

  // --- pieces of the screen -------------------------------------------------------------

  function typeChooser() {
    return h(
      "div",
      { class: "chips", role: "group", "aria-label": t("ui.project.headline") },
      REVIEW_TYPES.map((type) =>
        h(
          "button",
          {
            type: "button",
            class: "chip",
            "aria-pressed": String(form.review_type === type),
            onClick: () => {
              form.review_type = type;
              if (!state.speakersTouched) pickDefaultSpeakers();
              changed();
            },
          },
          t(`review_types.${type}`),
        ),
      ),
    );
  }

  function agendaEditor() {
    const validating = form.review_type === "validate_decision";
    return h(
      "div",
      { class: "agenda" },
      h(
        "div",
        { class: "row-between" },
        h("span", { class: "label" }, t("ui.project.agenda")),
        form.agenda.length < MAX_ITEMS
          ? h(
              "button",
              {
                type: "button",
                class: "link",
                onClick: () => {
                  form.agenda.push({ title: "", description: "" });
                  render();
                },
              },
              t("ui.project.add_item"),
            )
          : null,
      ),
      h(
        "ol",
        {},
        form.agenda.map((item, index) =>
          h(
            "li",
            {},
            h("span", { class: "number" }, `${index + 1}.`),
            h(
              "div",
              { class: "grow" },
              h("input", {
                type: "text",
                value: item.title,
                placeholder: t("ui.project.item_placeholder"),
                "aria-label": `${t("ui.project.agenda")} ${index + 1}`,
                onInput: (event) => {
                  item.title = event.target.value;
                },
              }),
              validating
                ? h("textarea", {
                    rows: 2,
                    value: item.description,
                    placeholder: t("ui.project.decision_placeholder"),
                    "aria-label": t("ui.project.decision_placeholder"),
                    onInput: (event) => {
                      item.description = event.target.value;
                    },
                  })
                : null,
            ),
            form.agenda.length > 1
              ? h(
                  "button",
                  {
                    type: "button",
                    class: "link",
                    onClick: () => {
                      form.agenda.splice(index, 1);
                      render();
                    },
                  },
                  t("ui.project.remove_item"),
                )
              : null,
          ),
        ),
      ),
    );
  }

  function choosePeople(highlightTags = []) {
    openPicker({
      profiles: state.profiles,
      selected: form.speaker_ids,
      max: state.preview?.max_speakers ?? 8,
      highlightTags,
      onDone: (ids) => {
        form.speaker_ids = ids;
        state.speakersTouched = true;
        changed();
      },
    });
  }

  function speakersBlock() {
    const chosen = form.speaker_ids.map((id) => state.profiles.find((p) => p.id === id)).filter(Boolean);
    const [min, max] = state.preview?.recommended_speakers ?? [4, 6];
    return h(
      "div",
      { class: "speakers" },
      h(
        "div",
        { class: "row-between" },
        h("span", { class: "label" }, t("ui.project.speakers")),
        h("button", { type: "button", class: "link", onClick: () => choosePeople() }, t("ui.project.change_speakers")),
      ),
      chosen.length
        ? h(
            "ul",
            { class: "people" },
            chosen.map((p) => h("li", {}, avatar(p, { size: 64 }), h("span", {}, p.name))),
          )
        : h("p", { class: "muted" }, t("ui.project.no_speakers")),
      h("small", { class: "muted" }, t("ui.project.speakers_hint", { min, max, limit: state.preview?.max_speakers ?? 8 })),
    );
  }

  function quorumNotice() {
    const missing = state.preview?.missing_viewpoints ?? [];
    if (!missing.length) return null;
    return h(
      "div",
      { class: "notice warning" },
      h("span", {}, t("ui.project.missing_viewpoints", { labels: missing.map((m) => m.label.toLowerCase()).join(", ") })),
      h(
        "button",
        { type: "button", class: "link", onClick: () => choosePeople(missing.map((m) => m.slug)) },
        t("ui.project.add_someone"),
      ),
    );
  }

  function optionsBlock() {
    const limit = Number.parseInt(form.max_calls, 10);
    const summary = t("ui.project.options_summary", {
      rounds: form.rounds,
      limit: limit > 0 ? t("ui.project.limit_summary", { count: limit }) : t("ui.project.no_limit_summary"),
    });
    return h(
      "details",
      {
        class: "options",
        open: state.optionsOpen,
        onToggle: (event) => {
          state.optionsOpen = event.target.open;
        },
      },
      h("summary", {}, summary),
      h(
        "div",
        { class: "options-body" },
        h(
          "label",
          { class: "field inline" },
          h("span", {}, t("ui.project.rounds")),
          h(
            "select",
            {
              onChange: (event) => {
                form.rounds = Number(event.target.value);
                changed();
              },
            },
            [1, 2, 3, 4].map((n) => h("option", { value: n, selected: n === form.rounds }, String(n))),
          ),
        ),
        h(
          "label",
          { class: "check" },
          h("input", {
            type: "checkbox",
            checked: form.pause_between_rounds,
            onChange: (event) => {
              form.pause_between_rounds = event.target.checked;
            },
          }),
          t("ui.project.pause"),
        ),
        h(
          "label",
          { class: "field inline" },
          h("span", {}, t("ui.project.max_calls")),
          h("input", {
            type: "number",
            min: 1,
            value: form.max_calls,
            inputmode: "numeric",
            onChange: (event) => {
              form.max_calls = event.target.value;
              render();
            },
          }),
          h("small", { class: "muted" }, t("ui.project.max_calls_hint")),
        ),
        h(
          "button",
          {
            type: "button",
            class: "secondary",
            onClick: () => {
              form.rounds = 1;
              form.speaker_ids = form.speaker_ids.slice(0, 3);
              state.speakersTouched = true;
              changed();
            },
          },
          t("ui.project.quick_mode"),
        ),
      ),
    );
  }

  function contextBlock() {
    const { included, left_out: leftOut, error } = state.context;
    const files = [...included.map((f) => f.path), ...form.excluded].sort();
    return h(
      "section",
      { class: "side-block" },
      h("h2", {}, t("ui.project.send_title")),
      error ? errorBox(error) : null,
      !state.project.folders.length ? h("p", { class: "muted" }, t("ui.project.no_folders")) : null,
      h(
        "ul",
        { class: "files" },
        files.map((path) =>
          h(
            "li",
            {},
            h(
              "label",
              { class: "check" },
              h("input", {
                type: "checkbox",
                checked: !form.excluded.has(path),
                onChange: (event) => {
                  if (event.target.checked) form.excluded.delete(path);
                  else form.excluded.add(path);
                  changed({ context: true });
                },
              }),
              h("span", { class: "mono" }, path),
            ),
          ),
        ),
      ),
      leftOut.length ? h("p", { class: "small muted" }, t("ui.project.left_out", { files: leftOut.join(", ") })) : null,
    );
  }

  function reviewsBlock() {
    return h(
      "section",
      { class: "side-block" },
      h("h2", {}, t("ui.project.recent")),
      state.reviews.length
        ? h(
            "ul",
            { class: "review-list" },
            state.reviews.map((review) => {
              const minutesReady = ["minutes_draft", "approved"].includes(review.status);
              const label =
                review.status === "approved" && review.decision
                  ? `${t("review_status.approved")} · ${t(`decisions.${review.decision}`)}`
                  : t(`review_status.${review.status}`);
              const colour =
                review.status === "approved" ? DECISION_COLOUR[review.decision] : STATUS_COLOUR[review.status];
              return h(
                "li",
                {},
                h(
                  "a",
                  { href: `#/revision/${review.id}${minutesReady ? "/acta" : ""}` },
                  h("strong", {}, review.question),
                  h("span", { class: `small text-${colour || "muted"}` }, label),
                ),
              );
            }),
          )
        : h("p", { class: "muted" }, t("ui.project.no_reviews")),
    );
  }

  // --- the screen ---------------------------------------------------------------------------

  function render() {
    if (!alive) return;
    if (!state.project) {
      mount(main, state.error ? errorBox(state.error, load) : h("p", { class: "muted" }, t("ui.common.loading")));
      return;
    }
    const project = state.project;
    const question = h("textarea", {
      rows: 4,
      value: form.question,
      placeholder: t("ui.project.question_placeholder"),
      onInput: (event) => {
        form.question = event.target.value;
      },
    });
    mount(
      main,
      h(
        "header",
        { class: "page-header" },
        h("div", {}, h("div", { class: "strong" }, project.name), h("div", { class: "muted" }, project.context)),
        h(
          "button",
          {
            type: "button",
            class: "secondary",
            onClick: () =>
              openProjectDialog(project, async () => {
                await reloadProjects();
                load();
              }),
          },
          t("ui.project.edit"),
        ),
      ),
      h(
        "div",
        { class: "columns" },
        h(
          "section",
          { class: "card main-card" },
          h("h1", {}, t("ui.project.headline")),
          typeChooser(),
          h("label", { class: "field" }, h("span", { class: "label" }, t("ui.project.question_label")), question),
          agendaEditor(),
          speakersBlock(),
          quorumNotice(),
          optionsBlock(),
          state.error ? errorBox(state.error) : null,
          h(
            "div",
            { class: "row-between" },
            h(
              "span",
              { class: "muted" },
              t("ui.project.estimate", { calls: state.preview?.estimated_calls ?? "…" }),
              " · ",
              t("ui.common.demo_note"),
            ),
            h(
              "button",
              { type: "button", class: "primary big", disabled: state.sending, onClick: convene },
              t("ui.project.convene"),
            ),
          ),
        ),
        h("aside", { class: "side" }, contextBlock(), reviewsBlock()),
      ),
    );
  }
}
