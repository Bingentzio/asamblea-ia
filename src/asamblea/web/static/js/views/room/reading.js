// The deep reading the review starts with: what one reader found, before the assembly.
// Its findings and its proposal are shown in their own places; here, the rest.
import { h } from "../../dom.js";
import { t } from "../../texts.js";

export function readingPanel(view) {
  const read = view.reading;
  if (!read) return null;
  const verdicts = (read.verdicts ?? []).filter((v) => v.verdict);
  return h(
    "section",
    { class: "card reading" },
    h("h2", {}, t("ui.room.reading")),
    h("p", {}, read.summary),
    verdicts.length
      ? h(
          "ul",
          {},
          verdicts.map((v) => h("li", {}, h("strong", {}, t("ui.room.item_number", { n: v.item })), ": ", v.verdict)),
        )
      : null,
    read.plan?.length
      ? [
          h("div", { class: "label small" }, t("ui.room.reading_plan")),
          h(
            "ol",
            {},
            read.plan.map((step) =>
              h("li", {}, step.step, step.effort ? h("span", { class: "muted" }, ` (${step.effort})`) : null),
            ),
          ),
        ]
      : null,
    view.effort_lines?.length
      ? h("ul", { class: view.effort?.over_by ? "effort over" : "effort" }, view.effort_lines.map((line) => h("li", {}, line)))
      : null,
    read.assumptions?.length
      ? [
          h("div", { class: "label small" }, t("ui.room.reading_assumptions")),
          h("ul", {}, read.assumptions.map((line) => h("li", {}, line))),
        ]
      : null,
    h("p", { class: "small muted" }, t("ui.room.reading_note")),
  );
}
