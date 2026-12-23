// Folded advanced options of the convene form, with sensible values by default.
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";

const ROUND_CHOICES = [1, 2, 3, 4];
const QUICK_MODE = { speakers: 3, rounds: 1 };

/** Folded advanced options: rounds, pause between rounds, early close, call cap and quick mode. */
export function options({ state, form, redraw, changed }) {
  // Without a cap of their own, real connections get one a little above the estimate.
  const fallback = state.preview?.default_max_calls ?? null;
  const typed = Number.parseInt(form.max_calls, 10);
  const limit = typed > 0 ? typed : fallback;
  const summary = tn("ui.project.options_summary", form.rounds, {
    rounds: form.rounds,
    limit: limit ? tn("ui.project.limit_summary", limit, { count: limit }) : t("ui.project.no_limit_summary"),
  });

  const rounds = h(
    "select",
    {
      onChange: (event) => {
        form.rounds = Number(event.target.value);
        changed();
      },
    },
    ROUND_CHOICES.map((n) => h("option", { value: n, selected: n === form.rounds }, String(n))),
  );
  const pause = h("input", {
    type: "checkbox",
    checked: form.pause_between_rounds,
    onChange: (event) => {
      form.pause_between_rounds = event.target.checked;
    },
  });
  const deepReading = h("input", {
    type: "checkbox",
    checked: form.deep_reading,
    onChange: (event) => {
      form.deep_reading = event.target.checked;
      changed();
    },
  });
  const closeEarly = h("input", {
    type: "checkbox",
    checked: form.close_early,
    onChange: (event) => {
      form.close_early = event.target.checked;
    },
  });
  const maxCalls = h("input", {
    type: "number",
    min: 1,
    value: form.max_calls,
    placeholder: fallback ?? "",
    inputmode: "numeric",
    onChange: (event) => {
      form.max_calls = event.target.value;
      redraw();
    },
  });
  const hours = h("input", {
    type: "number",
    min: 0.5,
    step: 0.5,
    value: form.hours_available,
    inputmode: "decimal",
    onChange: (event) => {
      form.hours_available = event.target.value;
    },
  });
  // Shown and typed in KB; kept in characters, as the server counts.
  const { min, max } = state.budgetBounds;
  const budget = h("input", {
    type: "number",
    min: Math.round(min / 1000),
    max: Math.round(max / 1000),
    step: 1,
    value: Math.round(form.budget / 1000),
    inputmode: "numeric",
    onChange: (event) => {
      const kb = Number.parseInt(event.target.value, 10);
      if (kb > 0) form.budget = Math.min(max, Math.max(min, kb * 1000));
      changed();
    },
  });
  const quickMode = h(
    "button",
    {
      type: "button",
      class: "secondary",
      onClick: () => {
        form.rounds = QUICK_MODE.rounds;
        state.speakersTouched = true;
        form.speaker_ids = form.speaker_ids.slice(0, QUICK_MODE.speakers);
        changed();
      },
    },
    t("ui.project.quick_mode"),
  );

  return h(
    "details",
    {
      class: "options",
      open: state.optionsOpen,
      onToggle: (event) => {
        state.optionsOpen = event.target.open; // So a redraw does not fold it again.
      },
    },
    h("summary", {}, summary),
    h(
      "div",
      { class: "options-body" },
      h("label", { class: "field inline" }, h("span", {}, t("ui.project.rounds")), rounds),
      h("label", { class: "check" }, deepReading, t("ui.project.deep_reading")),
      h("label", { class: "check" }, pause, t("ui.project.pause")),
      h("label", { class: "check" }, closeEarly, t("ui.project.close_early")),
      h(
        "label",
        { class: "field inline" },
        h("span", {}, t("ui.project.max_calls")),
        maxCalls,
        h(
          "small",
          { class: "muted" },
          fallback ? t("ui.project.max_calls_default_hint", { count: fallback }) : t("ui.project.max_calls_hint"),
        ),
      ),
      h(
        "label",
        { class: "field inline" },
        h("span", {}, t("ui.project.hours_available")),
        hours,
        h("small", { class: "muted" }, t("ui.project.hours_available_hint")),
      ),
      h(
        "label",
        { class: "field inline" },
        h("span", {}, t("ui.project.budget_option")),
        budget,
        h("small", { class: "muted" }, t("ui.project.budget_hint", { kb: Math.round(state.defaultBudget / 1000) })),
      ),
      quickMode,
    ),
  );
}
