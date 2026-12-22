// Above the room: the agenda, and the proposal on the table with its amendments.
import { speakerOf } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

export function agendaAndProposal(view) {
  return h("div", { class: "columns tight" }, agenda(view), proposal(view));
}

function agenda(view) {
  return h(
    "section",
    { class: "card" },
    h("h2", {}, t("ui.room.agenda")),
    h(
      "ol",
      { class: "agenda-list" },
      view.items.map((item) =>
        h(
          "li",
          {},
          `${item.position}. ${item.title}`,
          item.outcome ? h("span", { class: `badge outcome-${item.outcome}` }, t(`outcomes.${item.outcome}`)) : null,
        ),
      ),
    ),
  );
}

function proposal(view) {
  const several = view.items.length > 1;
  const amended = view.items.some((item) => item.amended_texts.length);
  const pending = view.amendments.filter((a) => a.status === "pending");
  // The centre of the debate: highlighted, as on the table of the assembly.
  return h(
    "section",
    { class: "card proposal-card" },
    h("h2", {}, t("ui.room.proposal")),
    view.items.map((item) =>
      h(
        "div",
        { class: "proposal" },
        several ? h("div", { class: "small muted" }, t("ui.room.item_number", { n: item.position })) : null,
        proposalText(item),
      ),
    ),
    amended ? h("p", { class: "small muted" }, t("ui.room.amended_note")) : null,
    pending.length ? pendingAmendments(view, pending) : null,
  );
}

/** The proposal, with the text added by incorporated amendments underlined. */
function proposalText(item) {
  if (!item.proposal) return h("p", { class: "muted" }, t("ui.room.no_proposal"));
  const marks = item.amended_texts.filter((text) => text && item.proposal.includes(text));
  const pieces = [];
  let rest = item.proposal;
  while (rest) {
    // The earliest amended text still ahead; everything is kept as text.
    const next = marks
      .map((text) => ({ text, at: rest.indexOf(text) }))
      .filter((mark) => mark.at >= 0)
      .sort((a, b) => a.at - b.at)[0];
    if (!next) {
      pieces.push(rest);
      break;
    }
    pieces.push(rest.slice(0, next.at), h("ins", {}, next.text));
    rest = rest.slice(next.at + next.text.length);
  }
  return h("p", {}, pieces);
}

function pendingAmendments(view, pending) {
  return h(
    "div",
    {},
    h("div", { class: "label small" }, t("ui.room.pending_amendments")),
    h(
      "ul",
      { class: "small" },
      pending.map((a) =>
        h(
          "li",
          {},
          t("ui.room.amendment_line", {
            name: speakerOf(view, a.proposer_id).name,
            old: a.old_text,
            new: a.new_text,
          }),
        ),
      ),
    ),
  );
}
