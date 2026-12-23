// The findings: what the reports and the debate claim, each once, with who raised
// it and who confirmed, qualified or rebutted it. The rounds are about this list.
import { speakerOf, stanceBadge } from "../../components.js";
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";

const names = (view, ids) => ids.map((id) => speakerOf(view, id).name).join(", ");

/** `folds` remembers what the person opened or closed, across redraws. */
export function findingsList(view, folds) {
  if (!view.findings?.length) return null;
  return h(
    "section",
    { class: "findings" },
    h(
      "details",
      { open: folds.get("findings") ?? view.phase === "rounds" },
      h(
        "summary",
        { onClick: (event) => folds.set("findings", !event.currentTarget.parentElement.open) },
        h("strong", {}, t("ui.room.findings")),
        " ",
        h("span", { class: "muted" }, tn("ui.room.findings_count", view.findings.length, { n: view.findings.length })),
      ),
      h("p", { class: "small muted" }, t(view.deep_reading ? "ui.room.findings_note_reading" : "ui.room.findings_note")),
      h("ol", { class: "finding-list" }, view.findings.map((finding) => findingRow(view, finding))),
    ),
  );
}

/** Of a deep reading: whether the app found what the finding cites. */
function citationBadge(checks) {
  if (checks?.not_found) return h("span", { class: "badge citation-missing" }, t("ui.room.citation_not_found"));
  if (checks?.verified || checks?.found_elsewhere) {
    return h("span", { class: "badge citation-found" }, t("ui.room.citation_found"));
  }
  return null;
}

function findingRow(view, finding) {
  const said = (stance, ids) =>
    ids.length ? h("span", { class: "finding-said" }, stanceBadge(stance), " ", names(view, ids)) : null;
  return h(
    "li",
    { class: "finding", id: `finding-${finding.number}`, value: finding.number },
    h("p", {}, finding.text),
    h(
      "div",
      { class: "small muted" },
      view.items.length > 1 ? `${t("ui.room.item_number", { n: finding.position })} · ` : null,
      finding.raised_by.length
        ? t("minutes.finding_raised_by", { names: names(view, finding.raised_by) })
        : finding.round === 0 ? t("minutes.finding_from_reading") : null,
      finding.round > 0 ? ` (${t("ui.room.finding_from_round", { n: finding.round })})` : null,
    ),
    h(
      "div",
      { class: "badges" },
      finding.seen_by_one && !finding.rebutted_by.length
        ? h("span", { class: "badge alone" },
            t(finding.raised_by.length ? "ui.room.finding_seen_by_one" : "ui.room.finding_unchecked"))
        : null,
      citationBadge(finding.citations),
      said("support", finding.confirmed_by),
      said("qualify", finding.qualified_by),
      said("rebut", finding.rebutted_by),
    ),
  );
}
