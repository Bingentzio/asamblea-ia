// Above the room: the agenda, and the proposal on the table with its amendments.
import { speakerOf } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

// Above this many characters, the proposal is trimmed so the hall stays in sight.
const LONG_PROPOSAL = 400;

/** `state.proposalWhole` remembers, across redraws, that the person asked for the whole text. */
export function agendaAndProposal(view, state, redraw) {
  return h("div", { class: "columns tight" }, agenda(view), proposal(view, state, redraw));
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

function proposal(view, state, redraw) {
  const several = view.items.length > 1;
  const long = view.items.reduce((sum, item) => sum + (item.proposal?.length ?? 0), 0) > LONG_PROPOSAL;
  const trimmed = long && !state.proposalWhole;
  const amended = view.items.some((item) => item.amended_texts.length);
  const pending = view.amendments.filter((a) => a.status === "pending");
  // Each item's text, with the pending amendments it could mark in place. The rest are
  // listed apart: those that add text at the end, those whose text is gone, and those
  // that change a piece another amendment already marks.
  const inPlace = new Set();
  const texts = new Map(
    view.items.map((item) => [
      item.id,
      proposalText(view, item, pending.filter((a) => a.agenda_item_id === item.id), inPlace),
    ]),
  );
  const elsewhere = pending.filter((a) => !inPlace.has(a));
  // The centre of the debate: highlighted, as on the table of the assembly.
  return h(
    "section",
    { class: trimmed ? "card proposal-card trimmed" : "card proposal-card" },
    h("h2", {}, t("ui.room.proposal")),
    view.items.map((item) =>
      h(
        "div",
        { class: "proposal" },
        several ? h("div", { class: "small muted" }, t("ui.room.item_number", { n: item.position })) : null,
        texts.get(item.id),
      ),
    ),
    long
      ? h(
          "button",
          {
            type: "button",
            class: "link",
            "aria-expanded": String(!trimmed),
            onClick: () => {
              state.proposalWhole = trimmed;
              redraw();
            },
          },
          trimmed ? t("ui.room.proposal_whole") : t("ui.room.proposal_less"),
        )
      : null,
    amended || pending.length ? legend(amended, pending.length > elsewhere.length) : null,
    elsewhere.length ? pendingAmendments(view, elsewhere) : null,
  );
}

function legend(amended, pendingInline) {
  return h(
    "p",
    { class: "small muted legend" },
    amended ? h("span", {}, h("ins", {}, t("ui.room.legend_incorporated"))) : null,
    pendingInline ? h("span", {}, h("del", {}, t("ui.room.legend_old")), " ", h("ins", { class: "pending" }, t("ui.room.legend_new"))) : null,
  );
}

/**
 * The proposal as it stands, everything as plain text:
 * - text added by incorporated amendments, underlined;
 * - pending amendments in place: the text they change struck through, the new one beside it.
 * Each pending amendment it manages to mark is added to `inPlace`.
 */
function proposalText(view, item, pending, inPlace) {
  if (!item.proposal) {
    return h("p", { class: "muted" }, t(view.deep_reading ? "ui.room.no_proposal_reading" : "ui.room.no_proposal"));
  }
  const marks = [
    ...item.amended_texts.filter(Boolean).map((text) => ({ text, draw: () => h("ins", {}, text) })),
    ...pending.filter((a) => a.old_text).map((a) => ({
      text: a.old_text,
      amendment: a,
      once: true, // An amendment changes one place: shown where its text first appears.
      draw: () => {
        const by = speakerOf(view, a.proposer_id).name;
        const why = a.reason ? `: ${a.reason}` : "";
        return h(
          "span",
          { class: "amendment-inline", title: t("ui.room.amendment_by", { name: by }) + why },
          h("del", {}, a.old_text),
          " ",
          h("ins", { class: "pending" }, a.new_text),
          h("sup", { class: "small" }, by),
        );
      },
    })),
  ];
  const pieces = [];
  let rest = item.proposal;
  while (rest) {
    // The earliest marked text still ahead.
    const next = marks
      .map((mark) => ({ mark, at: rest.indexOf(mark.text) }))
      .filter(({ at }) => at >= 0)
      .sort((a, b) => a.at - b.at)[0];
    if (!next) {
      pieces.push(rest);
      break;
    }
    pieces.push(rest.slice(0, next.at), next.mark.draw());
    rest = rest.slice(next.at + next.mark.text.length);
    if (next.mark.amendment) inPlace.add(next.mark.amendment);
    if (next.mark.once) marks.splice(marks.indexOf(next.mark), 1);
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
          t(a.old_text ? "ui.room.amendment_line" : "ui.room.addition_line", {
            name: speakerOf(view, a.proposer_id).name,
            old: a.old_text,
            new: a.new_text,
          }),
          a.effort ? ` ${t("ui.room.amendment_effort", { effort: a.effort })}` : null,
        ),
      ),
    ),
  );
}
