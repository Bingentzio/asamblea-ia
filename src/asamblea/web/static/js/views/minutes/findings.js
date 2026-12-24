// The findings in the minutes: what became of each one, drawn as a flow, and what the
// debate added to the reports or to the deep reading.
import { speakerOf } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { list, section, step } from "./parts.js";

/** A finding with who said it and what the others made of it. */
function findingLine(view, finding) {
  const who = (ids) => ids.map((id) => speakerOf(view, id).name).join(", ");
  const parts = [t("minutes.finding", { number: finding.number, position: finding.position, text: finding.text })];
  if (finding.raised_by.length) parts.push(t("minutes.finding_raised_by", { names: who(finding.raised_by) }));
  else if (finding.round === 0) parts.push(t("minutes.finding_from_reading"));
  for (const key of ["confirmed_by", "qualified_by", "rebutted_by"]) {
    if (finding[key].length) parts.push(t(`minutes.finding_${key}`, { names: who(finding[key]) }));
  }
  if (finding.citations?.not_found) parts.push(t("minutes.finding_citation_not_found"));
  else if (finding.citations?.verified || finding.citations?.found_elsewhere) parts.push(t("minutes.finding_citation_found"));
  return parts.join(" ");
}

/** What only one speaker saw and nobody checked, first; every finding, one click away. */
export function findings(view, all, readOnly) {
  if (!all?.length) return null;
  // With the reading alone nobody checked any of them: just the list.
  if (readOnly) {
    return section(
      "findings",
      t("minutes.findings"),
      findingsFlow(all, true),
      h("details", {}, h("summary", {}, t("ui.minutes.all_findings", { n: all.length })), list(all.map((f) => findingLine(view, f)))),
    );
  }
  const alone = all.filter((f) => f.seen_by_one && !f.rebutted_by.length);
  return section(
    "findings",
    t("minutes.findings"),
    findingsFlow(all, false),
    h("h3", {}, t("minutes.seen_by_one")),
    h("p", { class: "small muted" }, t("minutes.seen_by_one_note")),
    alone.length ? list(alone.map((f) => findingLine(view, f))) : h("p", {}, t("minutes.none")),
    h(
      "details",
      {},
      h("summary", {}, t("ui.minutes.all_findings", { n: all.length })),
      list(all.map((f) => findingLine(view, f))),
    ),
  );
}

/** What the rounds added to the initial reports, counted without AI. Older minutes lack it. */
const FATES = ["confirmed", "qualified", "rebutted", "alone"];

const CITED = ["cited", "not_cited", "no_citation"];

/** What became of one finding: the strongest thing anyone else said about it. */
function fateOf(finding) {
  if (finding.rebutted_by.length) return "rebutted";
  if (finding.qualified_by.length) return "qualified";
  if (finding.confirmed_by.length) return "confirmed";
  return "alone";
}

/** With the reading alone nobody judged anything: what the app can say is whether the citation exists. */
function citedOf(finding) {
  if (finding.citations?.not_found) return "not_cited";
  if (finding.citations?.verified || finding.citations?.found_elsewhere) return "cited";
  return "no_citation";
}

function originOf(finding) {
  if (finding.round > 0) return "rounds";
  return finding.raised_by.length ? "reports" : "reading";
}

/**
 * Where the findings came from and what became of them, as one bar per origin:
 * the picture of how much of what was said somebody else put to the test.
 */
function findingsFlow(all, readOnly) {
  const kinds = readOnly ? CITED : FATES;
  const kindOf = readOnly ? citedOf : fateOf;
  const rows = ["reading", "reports", "rounds"]
    .map((origin) => ({ origin, found: all.filter((f) => originOf(f) === origin) }))
    .filter((row) => row.found.length);
  const widest = Math.max(...rows.map((row) => row.found.length));
  const numbers = (found) => found.map((f) => f.number).join(", ");
  return h(
    "div",
    { class: "flow" },
    rows.map((row) =>
      h(
        "div",
        { class: "flow-row" },
        h("span", { class: "flow-origin" }, h("strong", {}, String(row.found.length)), " ", t(`ui.minutes.flow_origin_${row.origin}`)),
        h("span", { class: "flow-arrow", "aria-hidden": "true" }, "→"),
        h(
          "span",
          { class: "flow-bar", style: `width:${(100 * row.found.length) / widest}%` },
          kinds.map((kind) => {
            const found = row.found.filter((f) => kindOf(f) === kind);
            if (!found.length) return null;
            const label = `${t(`ui.minutes.flow_${kind}`)}: ${found.length} (${t("ui.minutes.flow_numbers", { numbers: numbers(found) })})`;
            return h("span", { class: `flow-part flow-${kind}`, style: `flex:${found.length}`, title: label, "aria-label": label, role: "img" }, String(found.length));
          }),
        ),
      ),
    ),
    h(
      "ul",
      { class: "flow-legend" },
      kinds.map((kind) => {
        const count = all.filter((f) => kindOf(f) === kind).length;
        return count ? h("li", {}, h("span", { class: `swatch flow-${kind}`, "aria-hidden": "true" }), `${t(`ui.minutes.flow_${kind}`)}: ${count}`) : null;
      }),
    ),
  );
}

export function contribution(view, added, afterReading, all) {
  if (!added) return null;
  // After a deep reading there are no reports: the rounds are compared with the reading.
  const after = afterReading ? "_reading" : "";
  const lines = [];
  if (added.findings_in_rounds?.length) {
    lines.push(t(`minutes.contribution_new_findings${after}`, { numbers: added.findings_in_rounds.join(", ") }));
  }
  // Minutes written before the numbers were kept only have how many.
  for (const kind of ["confirmed", "rebutted"]) {
    if (added[`${kind}_numbers`]?.length) {
      lines.push(t(`minutes.contribution_${kind}_numbers`, { numbers: added[`${kind}_numbers`].join(", ") }));
    } else if (added[`findings_${kind}`]) {
      lines.push(t(`minutes.contribution_${kind}`, { count: added[`findings_${kind}`] }));
    }
  }
  for (const change of added.position_changes) lines.push(changeLine(view, change));
  if (added.amendments_incorporated.length) {
    lines.push(t("minutes.contribution_amendments", { numbers: added.amendments_incorporated.join(", ") }));
  }
  if (added.objections_standing) {
    lines.push(t("minutes.contribution_objections", { count: added.objections_standing }));
  }
  if (!lines.length) lines.push(t("minutes.contribution_nothing"));
  if (added.closed_early) lines.push(t(`minutes.closed_early_${added.closed_early}`));
  return section(
    "contribution",
    t("minutes.contribution"),
    debateSteps(added, all, afterReading),
    h("details", {}, h("summary", {}, t("ui.minutes.steps_detail")), h("p", { class: "small muted" }, t(`minutes.contribution_note${after}`)), list(lines)),
  );
}

function changeLine(view, change) {
  const line = t("minutes.position_change", {
    name: speakerOf(view, change.profile_id).name,
    position: change.position,
    before: t(`stances.${change.before}`),
    after: t(`stances.${change.after}`),
  });
  return change.convinced_by ? `${line} ${t("minutes.convinced_by", { reason: change.convinced_by })}` : line;
}

/** What the debate added, as three steps joined by arrows: before it, in the rounds, and what is left. */
function debateSteps(added, all, afterReading) {
  const before = (all ?? []).filter((f) => f.round === 0).length;
  const count = (kind) => added[`${kind}_numbers`]?.length ?? added[`findings_${kind}`] ?? 0;
  const arrow = () => h("span", { class: "step-arrow", "aria-hidden": "true" }, "→");
  return h(
    "div",
    { class: "steps" },
    step(t(`ui.minutes.steps_before${afterReading ? "_reading" : ""}`), [[before, "findings"]]),
    arrow(),
    step(t("ui.minutes.steps_rounds"), [
      [added.findings_in_rounds?.length ?? 0, "new", "new"],
      [count("confirmed"), "confirmed", "support"],
      [count("rebutted"), "rebutted", "rebut"],
    ]),
    arrow(),
    step(t("ui.minutes.steps_after"), [
      [added.amendments_incorporated.length, "amendments", "support"],
      [added.position_changes.length, "changes"],
      [added.objections_standing ?? 0, "objections", "rebut"],
    ]),
  );
}
