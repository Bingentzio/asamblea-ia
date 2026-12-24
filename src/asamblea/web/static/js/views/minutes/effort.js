// The work a decision adds up to, as a bar against the hours the person has.
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { section } from "./parts.js";

function hoursText(value) {
  return `${Number(value).toLocaleString(document.documentElement.lang || "es")} h`;
}

/** The plan and the amendments on one bar, against the hours the person has. */
function hoursBar(work) {
  const scale = Math.max(work.total_hours, work.available ?? 0);
  if (!scale) return null;
  const share = (hours) => `${(100 * hours) / scale}%`;
  const parts = [
    ["plan", work.plan_hours],
    ["amendments", work.amendment_hours],
  ].filter(([, hours]) => hours);
  return h(
    "div",
    { class: work.over_by ? "hours over" : "hours" },
    h(
      "div",
      { class: "hours-track" },
      parts.map(([kind, hours]) =>
        h("span", { class: `hours-part hours-${kind}`, style: `width:${share(hours)}`, title: `${t(`ui.minutes.hours_${kind}`)}: ${hoursText(hours)}` }),
      ),
      work.available ? h("span", { class: "hours-limit", style: `left:${share(work.available)}`, "aria-hidden": "true" }) : null,
    ),
    h(
      "ul",
      { class: "flow-legend" },
      parts.map(([kind, hours]) => h("li", {}, h("span", { class: `swatch hours-${kind}`, "aria-hidden": "true" }), `${t(`ui.minutes.hours_${kind}`)}: ${hoursText(hours)}`)),
      work.available ? h("li", {}, h("span", { class: "swatch hours-limit-swatch", "aria-hidden": "true" }), t("ui.minutes.hours_available", { hours: hoursText(work.available) })) : null,
      work.over_by ? h("li", { class: "hours-over-by" }, t("ui.minutes.hours_over", { hours: hoursText(work.over_by) })) : null,
    ),
  );
}

/** The hours of the plan and the amendments, added up without AI. */
export function effortBlock(view, work) {
  if (!work || !view.effort_lines?.length) return null;
  return section(
    "effort",
    t("minutes.effort"),
    hoursBar(work),
    h("details", {}, h("summary", {}, t("ui.minutes.hours_detail")), h("p", { class: "small muted" }, t("minutes.effort_note")),
      h("ul", { class: work.over_by ? "effort over" : "effort" }, view.effort_lines.map((line) => h("li", {}, line)))),
  );
}
