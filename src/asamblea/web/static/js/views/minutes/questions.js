// Ruegos y preguntas: after the debate, the person asks a participant, everyone or the
// secretary. Each question is one call; the answers never change the minutes.
import { errorBox, person, speakerOf } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

export function questionsCard({ state, ask, redraw }) {
  const view = state.view;
  if (!view) return null;
  const asking = state.asking; // { target, text }
  const select = h(
    "select",
    { onChange: (e) => (asking.target = e.target.value) },
    h("option", { value: "secretary", selected: asking.target === "secretary" }, t("ui.questions.to_secretary")),
    h("option", { value: "all", selected: asking.target === "all" }, t("ui.questions.to_all")),
    view.speakers.map((s) => h("option", { value: s.id, selected: asking.target === s.id }, `${s.name} · ${s.title}`)),
  );
  const box = h("textarea", {
    rows: 2,
    "aria-label": t("ui.questions.question"),
    value: asking.text,
    placeholder: t("ui.questions.placeholder"),
    onInput: (e) => (asking.text = e.target.value),
  });
  const pending = (state.questions ?? []).some((q) => q.status === "pending");
  return h(
    "section",
    { class: "card questions" },
    h("h2", {}, t("ui.questions.title")),
    h("p", { class: "small muted" }, t("ui.questions.intro")),
    (state.questions ?? []).map((q) => questionBlock(view, q)),
    h(
      "form",
      {
        class: "question-form",
        onSubmit: (event) => {
          event.preventDefault();
          ask();
        },
      },
      h("label", { class: "field inline" }, h("span", {}, t("ui.questions.to")), select),
      box,
      h(
        "div",
        { class: "row-between" },
        h("small", { class: "muted" }, t("ui.questions.cost")),
        h("button", { type: "submit", class: "secondary", disabled: pending }, pending ? t("ui.questions.waiting") : t("ui.questions.ask")),
      ),
    ),
    state.questionError ? errorBox(state.questionError) : null,
  );
}

function questionBlock(view, q) {
  const asked =
    q.target === "all"
      ? t("ui.questions.asked_all")
      : q.target === "secretary"
        ? t("ui.questions.asked_secretary")
        : t("ui.questions.asked_to", { target: speakerOf(view, q.target).name });
  const body =
    q.status === "pending"
      ? h("p", { class: "muted", role: "status" }, t("ui.questions.waiting"))
      : q.status === "failed"
        ? h("p", { class: "text-rebut" }, t("ui.questions.failed"), " ", h("small", { class: "muted" }, q.error))
        : h(
            "ul",
            { class: q.answers.length > 1 ? "answers side-by-side" : "answers" },
            q.answers.map((a) => answerBlock(view, a)),
          );
  return h(
    "article",
    { class: "question" },
    h("p", { class: "question-text" }, h("span", { class: "label" }, asked), " ", q.text),
    body,
  );
}

function answerBlock(view, answer) {
  const speaker = answer.profile_id ? speakerOf(view, answer.profile_id) : null;
  return h(
    "li",
    { class: "answer" },
    speaker ? person(speaker, { size: 40 }) : h("strong", {}, t("ui.questions.secretary")),
    // Models' text is always shown as text.
    h("p", {}, answer.text),
  );
}
