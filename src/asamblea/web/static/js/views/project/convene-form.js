// The convene form: type, question, agenda, speakers, quorum warning and options.
//
// ctx (from index.js): { state, form, redraw, changed, convene, choosePeople,
// setReviewType, chooseSpeakers }. Typing only updates `form`; choices that
// change the estimate call `changed`, which redraws.
import { errorBox, linkButton, person } from "../../components.js";
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";
import { accountName } from "../connections.js";
import { options } from "./options.js";

const REVIEW_TYPES = ["validate_decision", "code_review", "assess_idea", "explore_options"];
const MAX_AGENDA_ITEMS = 3;

export function conveneForm(ctx) {
  const { state, form } = ctx;
  return h(
    "section",
    { class: "card main-card" },
    h("h1", {}, t("ui.project.headline")),
    templatesRow(ctx),
    typeChooser(ctx),
    questionField(ctx),
    agendaEditor(ctx),
    speakers(ctx),
    quorumWarning(ctx),
    readingNotices(ctx),
    options(ctx),
    state.error ? errorBox(state.error) : null,
    howItStarts(ctx),
    h(
      "div",
      { class: "row-between convene-footer" },
      h(
        "div",
        { class: "convene-facts" },
        connectionPicker(ctx),
        // What it will spend, and with which account: one line each.
        h(
          "div",
          { class: "muted small convene-notes" },
          h("span", {}, estimate(state.preview, form.deep_reading)),
          form.deep_reading ? h("span", {}, t("ui.project.reading_first")) : null,
          h("span", {}, connectionNote(ctx)),
        ),
      ),
      h(
        "button",
        { type: "button", class: "primary big", disabled: state.sending, onClick: ctx.convene },
        t("ui.project.convene"),
      ),
    ),
  );
}

/** "Unas 17 llamadas y unos 130 mil tokens". */
function estimate(preview, deepReading) {
  const size = (tokens) =>
    tokens === undefined ? "…" : tokens >= 1000 ? t("ui.project.thousands", { count: Math.round(tokens / 1000) }) : tokens;
  // With a deep reading first: one call, and the total only if it goes to the assembly.
  const text = deepReading
    ? t("ui.project.estimate_reading", {
        calls: preview?.estimated_calls ?? "…", reading: size(preview?.reading_tokens), tokens: size(preview?.estimated_tokens),
      })
    : t("ui.project.estimate", { calls: preview?.estimated_calls ?? "…", tokens: size(preview?.estimated_tokens) });
  // Said only when the figure comes from this project's own real assemblies.
  const past = preview?.estimate_from_reviews;
  return past ? `${text} · ${tn("ui.project.estimate_from_reviews", past, { n: past })}` : text;
}

function connectionPicker({ state, form, setConnection }) {
  if (state.connections.length < 2) return null;
  return h(
    "label",
    { class: "field inline connection-picker" },
    h("span", { class: "label" }, t("ui.project.connection")),
    h(
      "select",
      { onChange: (event) => setConnection(Number(event.target.value)) },
      state.connections.map((c) =>
        h("option", { value: c.id, selected: c.id === form.connection_id }, `${c.name} (${t(`ui.connections.kinds.${c.kind}`)})`),
      ),
    ),
  );
}

/** What the chosen connection means: the demo spends nothing; Claude Code shows its account. */
function connectionNote({ state, form }) {
  const connection = state.connections.find((c) => c.id === form.connection_id);
  if (!connection || connection.kind === "demo") return t("ui.common.demo_note");
  const account = state.account;
  if (!account || account.loading) return t("ui.project.account_checking");
  if (account.error) return h("span", { class: "text-rebut" }, t("ui.project.account_failed", { message: account.error.message }));
  if (!account.data?.logged_in) return h("a", { href: "#/conexiones", class: "text-qualify strong" }, t("ui.project.not_logged_in"));
  return h("span", { class: "strong" }, t("ui.project.account", { who: accountName(account.data) }));
}

/** The kinds of review, and under them when to choose the one chosen. */
function typeChooser({ form, setReviewType }) {
  return h(
    "div",
    { class: "type-chooser" },
    h(
      "div",
      { class: "chips", role: "group", "aria-label": t("ui.project.headline") },
      REVIEW_TYPES.map((type) =>
        h(
          "button",
          {
            type: "button",
            class: "chip",
            title: t(`review_type_hints.${type}`),
            "aria-pressed": String(form.review_type === type),
            "aria-describedby": form.review_type === type ? "review-type-hint" : null,
            onClick: () => setReviewType(type),
          },
          t(`review_types.${type}`),
        ),
      ),
    ),
    h("p", { id: "review-type-hint", class: "small type-hint" }, t(`review_type_hints.${form.review_type}`)),
  );
}

/** Saved questions: start from one, or keep this one for next time. */
function templatesRow({ state, useTemplate, saveTemplate, removeTemplate }) {
  // The question is typed without drawing again, so "save" is always offered: with
  // nothing written, the app says so.
  const templates = state.templates ?? [];
  const select = h(
    "select",
    {
      onChange: (event) => {
        const chosen = templates.find((tpl) => String(tpl.id) === event.target.value);
        if (chosen) useTemplate(chosen);
      },
    },
    h("option", { value: "" }, t("ui.templates.none_chosen")),
    templates.map((tpl) => h("option", { value: String(tpl.id) }, tpl.name)),
  );
  const note = state.templateNote;
  return h(
    "div",
    { class: "templates-row" },
    templates.length ? h("label", { class: "field inline" }, h("span", { class: "small" }, t("ui.templates.use")), select) : null,
    h("button", { type: "button", class: "link small", onClick: saveTemplate }, t("ui.templates.save")),
    templates.length
      ? h(
          "details",
          { class: "templates-manage" },
          h("summary", { class: "small muted" }, t("ui.templates.manage")),
          h(
            "ul",
            { class: "plain-list" },
            templates.map((tpl) =>
              h("li", {}, tpl.name, " ", h("button", { type: "button", class: "link small", onClick: () => removeTemplate(tpl) }, t("ui.templates.remove"))),
            ),
          ),
        )
      : null,
    note?.text ? h("small", { class: "muted", role: "status" }, note.text) : null,
    note?.error ? errorBox(note.error) : null,
  );
}

function questionField({ form }) {
  const question = h("textarea", {
    rows: 3,
    value: form.question,
    placeholder: t(`ui.project.question_placeholder_${form.review_type}`),
    onInput: (event) => {
      form.question = event.target.value;
    },
  });
  return h("label", { class: "field" }, h("span", { class: "label" }, t("ui.project.question_label")), question);
}

function agendaEditor({ form, redraw }) {
  // To validate a decision, each item carries the decision itself.
  const validating = form.review_type === "validate_decision";
  const canAdd = form.agenda.length < MAX_AGENDA_ITEMS;
  const canRemove = form.agenda.length > 1;

  const itemRow = (item, index) =>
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
          "aria-label": t("ui.project.agenda_item_label", { n: index + 1 }),
          onInput: (event) => {
            item.title = event.target.value;
          },
        }),
        validating ? decisionBox(item) : null,
      ),
      canRemove
        ? linkButton(t("ui.project.remove_item"), () => {
            form.agenda.splice(index, 1);
            redraw();
          })
        : null,
    );

  return h(
    "div",
    { class: "agenda" },
    h(
      "div",
      { class: "row-between" },
      h("span", { class: "label" }, t("ui.project.agenda")),
      canAdd
        ? linkButton(t("ui.project.add_item"), () => {
            form.agenda.push({ title: "", description: "" });
            redraw();
          })
        : null,
    ),
    validating ? h("p", { class: "small muted" }, t("ui.project.decision_hint")) : null,
    h("ol", {}, form.agenda.map(itemRow)),
  );
}

/**
 * A decision to validate is a statement ("El precio será 4,99 €"). A question
 * ("¿Es correcto el precio?", "tendrá público o no") leaves nothing to amend.
 */
function looksLikeAQuestion(text) {
  const clean = text.trim();
  return clean.includes("?") || /\bo no\.?$/i.test(clean);
}

function speakers({ state, form, choosePeople, useTeam }) {
  const chosen = form.speaker_ids.map((id) => state.profiles.find((p) => p.id === id)).filter(Boolean);
  const [min, max] = state.preview?.recommended_speakers ?? [4, 6];
  const limit = state.preview?.max_speakers ?? 8;
  return h(
    "div",
    { class: "speakers" },
    h(
      "div",
      { class: "row-between" },
      h("span", { class: "label" }, t("ui.project.speakers")),
      linkButton(t("ui.project.change_speakers"), () => choosePeople()),
    ),
    chosen.length
      ? // Pointing at a face shows their card, with their model: it is changed in Participants.
        h("ul", { class: "people" }, chosen.map((p) => h("li", {}, person(p, { size: 56 }))))
      : h("p", { class: "muted" }, t("ui.project.no_speakers")),
    h("small", { class: "muted" }, t("ui.project.speakers_hint", { min, max, limit })),
    teamsRow({ state, form, useTeam }),
  );
}

/** The project's teams: one click convenes them; the usual one comes chosen. */
function teamsRow({ state, form, useTeam }) {
  const teams = state.teams?.teams ?? [];
  if (!teams.length) return h("small", { class: "muted teams-row" }, t("ui.teams.none_in_project"));
  // Compared with its members who fit this project, as useTeam chooses them.
  const here = new Set(state.profiles.map((p) => p.id));
  const same = (team) => team.profile_ids.filter((id) => here.has(id)).join() === form.speaker_ids.join();
  return h(
    "div",
    { class: "teams-row", role: "group", "aria-label": t("ui.teams.label") },
    h("span", { class: "small muted" }, t("ui.teams.label")),
    teams.map((team) =>
      h(
        "button",
        { type: "button", class: "chip", "aria-pressed": String(same(team)), onClick: () => useTeam(team) },
        team.name,
        team.id === state.teams.usual_team_id ? h("span", { class: "chip-count" }, t("ui.teams.usual")) : null,
      ),
    ),
  );
}

/** "Nadie va a mirar: …", computed without AI from the speakers' tags. Never blocks. */
function quorumWarning({ state, choosePeople }) {
  const missing = state.preview?.missing_viewpoints ?? [];
  if (!missing.length) return null;
  const labels = missing.map((m) => m.label.toLowerCase()).join(", ");
  return h(
    "div",
    { class: "notice warning" },
    h("span", {}, t("ui.project.missing_viewpoints", { labels })),
    linkButton(t("ui.project.add_someone"), () => choosePeople(missing.map((m) => m.slug))),
  );
}


/** Nobody reads in depth; who searches the internet. Computed without AI; never blocks. */
function readingNotices({ state }) {
  const preview = state.preview;
  if (!preview) return null;
  const names = preview.searching_web ?? [];
  const both = preview.reading_and_searching ?? [];
  const idle = preview.nothing_to_read ?? [];
  return [
    preview.nobody_reads_deep ? h("div", { class: "notice warning" }, t("ui.project.nobody_reads_deep")) : null,
    preview.one_reads_deep
      ? h("div", { class: "notice" }, t("ui.project.one_reads_deep", { name: preview.one_reads_deep }))
      : null,
    idle.length ? h("p", { class: "small notice" }, t("ui.project.nothing_to_read", { names: idle.join(", ") })) : null,
    names.length ? h("p", { class: "small notice" }, t("ui.project.searching_web", { names: names.join(", ") })) : null,
    both.length ? h("div", { class: "notice warning" }, t("ui.project.reading_and_searching", { names: both.join(", ") })) : null,
  ];
}

/**
 * When validating a decision, the decision itself; a warning if it reads like a
 * question. Checked when leaving the box, and only the warning changes: a redraw
 * there would swallow the click that took the focus away.
 */
function decisionBox(item) {
  const warning = h("p", { class: "small notice warning" }, t("ui.project.decision_is_a_question"));
  const check = () => {
    warning.hidden = !looksLikeAQuestion(item.description);
  };
  check();
  return [
    h("textarea", {
      rows: 2,
      value: item.description,
      placeholder: t("ui.project.decision_placeholder"),
      "aria-label": t("ui.project.decision_placeholder"),
      onInput: (event) => {
        item.description = event.target.value;
      },
      onChange: check,
    }),
    warning,
  ];
}

/** How it starts is not an advanced option: it decides what every speaker reads first, so
 *  it is in sight, with what each choice means. */
function howItStarts({ form, changed }) {
  const box = h("input", {
    type: "checkbox",
    checked: form.deep_reading,
    onChange: (event) => {
      form.deep_reading = event.target.checked;
      changed();
    },
  });
  return h(
    "div",
    { class: "how-it-starts" },
    h("label", { class: "check" }, box, t("ui.project.deep_reading")),
    h("p", { class: "muted small" }, t(form.deep_reading ? "ui.project.with_reading" : "ui.project.without_reading")),
  );
}
