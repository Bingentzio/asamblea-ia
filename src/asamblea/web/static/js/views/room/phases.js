// The phases of the review, with the current one marked.
import { h } from "../../dom.js";
import { t } from "../../texts.js";

export function phases(view) {
  // With a deep reading there are no reports: the reading, and the person's decision.
  const before = view.deep_reading
    ? [{ key: "reading", label: t("ui.room.phase_reading") }, { key: "read", label: t("ui.room.phase_read") }]
    : [
        { key: "initial_reports", label: t("ui.room.phase_initial_reports") },
        { key: "proposal", label: t("ui.room.phase_proposal") },
      ];
  const steps = [
    ...before,
    ...Array.from({ length: view.rounds_planned }, (_, i) => ({
      key: `round-${i + 1}`,
      label: t("ui.room.phase_round", { n: i + 1 }),
    })),
    { key: "minutes", label: t("ui.room.phase_minutes") },
  ];
  const currentKey = {
    rounds: `round-${view.current_round}`,
    done: "minutes",
  }[view.phase] ?? view.phase;
  const current = steps.findIndex((step) => step.key === currentKey);
  const finished = view.phase === "done";
  // A round nobody spoke in was not held (the person kept the reading, or the debate
  // was closed early): it is not shown as done.
  const held = (step) => !step.key.startsWith("round-") || view.statements.some((s) => `round-${s.round}` === step.key);
  const past = (index) => index < current || finished;

  return h(
    "ol",
    { class: "phases", "aria-label": t("ui.room.phases_label") },
    steps.map((step, index) =>
      h(
        "li",
        {
          class: past(index) ? (held(step) ? "done" : "skipped") : index === current ? "current" : null,
          "aria-current": index === current ? "step" : null,
        },
        step.label,
        past(index) && !held(step) ? ` (${t("ui.room.phase_not_held")})` : null,
        index === current && view.is_running ? ` (${t("ui.room.in_progress")})` : null,
      ),
    ),
  );
}
