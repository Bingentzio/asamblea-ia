// The convene form: type, question, agenda, speakers, quorum warning and options.
//
// ctx (from index.js): { state, form, redraw, changed, convene, choosePeople,
// setReviewType, chooseSpeakers }. Typing only updates `form`; choices that
// change the estimate call `changed`, which redraws.
import { avatar, errorBox } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { options } from "./options.js";

const REVIEW_TYPES = ["validate_decision", "code_review", "propose_changes", "assess_idea"];
const MAX_AGENDA_ITEMS = 3;

export function conveneForm(ctx) {
  const { state } = ctx;
  return h(
    "section",
    { class: "card main-card" },
    h("h1", {}, t("ui.project.headline")),
    typeChooser(ctx),
    questionField(ctx),
    agendaEditor(ctx),
    speakers(ctx),
    quorumWarning(ctx),
    options(ctx),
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
        { type: "button", class: "primary big", disabled: state.sending, onClick: ctx.convene },
        t("ui.project.convene"),
      ),
    ),
  );
}

function typeChooser({ form, setReviewType }) {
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
          onClick: () => setReviewType(type),
        },
        t(`review_types.${type}`),
      ),
    ),
  );
}

function questionField({ form }) {
  const question = h("textarea", {
    rows: 4,
    value: form.question,
    placeholder: t("ui.project.question_placeholder"),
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
    h("ol", {}, form.agenda.map(itemRow)),
  );
}

function speakers({ state, form, choosePeople }) {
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
      ? h("ul", { class: "people" }, chosen.map((p) => h("li", {}, avatar(p, { size: 64 }), h("span", {}, p.name))))
      : h("p", { class: "muted" }, t("ui.project.no_speakers")),
    h("small", { class: "muted" }, t("ui.project.speakers_hint", { min, max, limit })),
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

function linkButton(label, onClick) {
  return h("button", { type: "button", class: "link", onClick }, label);
}
