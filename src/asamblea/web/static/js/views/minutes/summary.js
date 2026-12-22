// The minutes as the person reads them: the result first, then agreements,
// tasks, votes, disagreements and what they rest on. Built from the minutes'
// data, not from their text. The full text stays one click away.
import { speakerOf, voteLabel } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const CONFIDENCE_COLOUR = { high: "support", medium: "qualify", low: "rebut" };
const VOTE_ORDER = ["for", "abstain", "against"];
const BASIS_ORDER = ["code", "document", "person", "general_knowledge", "assumption"];

export function minutesSummary(view, minutes) {
  const { secretary, items } = minutes.payload;
  return [
    resultCard(view, secretary),
    secretary.idea ? ideaBlock(secretary.idea) : null,
    agreements(items),
    tasks(secretary.tasks),
    ballot(view, items),
    disagreements(view, minutes.payload),
    assumptions(secretary.assumptions_to_check),
    backing(minutes.payload.evidence_basis),
  ];
}

/** The first sentence, as a headline, and the rest. A dot inside a word (notifications.py) does not end it. */
export function splitHeadline(text) {
  const match = text.trim().match(/^(.+?[.!?])\s+(\S[\s\S]*)$/);
  return match ? [match[1], match[2]] : [text.trim(), ""];
}

function resultCard(view, secretary) {
  const colour = CONFIDENCE_COLOUR[secretary.confidence] ?? "qualify";
  const [headline, rest] = splitHeadline(secretary.summary ?? "");
  return h(
    "section",
    { class: "result-card" },
    h(
      "div",
      {},
      view.connection_kind === "demo" ? h("p", { class: "small muted" }, t("minutes.demo_warning")) : null,
      h("h1", {}, headline),
      rest ? h("p", { class: "lead" }, rest) : null,
      secretary.final_proposal
        ? h("div", { class: "final-proposal" }, h("div", { class: "label" }, t("ui.minutes.final_proposal")), h("p", {}, secretary.final_proposal))
        : null,
    ),
    h(
      "div",
      { class: `confidence tone-${colour}` },
      h("strong", {}, t("ui.minutes.confidence", { level: t(`confidence.${secretary.confidence}`) })),
      secretary.confidence_reason ? h("p", {}, secretary.confidence_reason) : null,
    ),
  );
}

function ideaBlock(idea) {
  return section("idea",
    t("minutes.idea"),
    idea.must_be_true.length
      ? [h("div", { class: "label" }, t("minutes.idea_must_be_true")), list(idea.must_be_true)]
      : null,
    idea.most_doubtful ? [h("div", { class: "label" }, t("minutes.idea_most_doubtful")), h("p", {}, idea.most_doubtful)] : null,
    idea.cheapest_test ? [h("div", { class: "label" }, t("minutes.idea_cheapest_test")), h("p", {}, idea.cheapest_test)] : null,
  );
}

function agreements(items) {
  return section("agreements",
    t("ui.minutes.agreements"),
    items.map((item) =>
      h(
        "div",
        { class: "row-item" },
        h(
          "div",
          { class: "row-between" },
          h("span", { class: "muted small" }, t("minutes.item_heading", { position: item.position, title: item.title })),
          h("span", { class: `badge outcome-${item.outcome}` }, t(`outcomes.${item.outcome}`)),
        ),
        h("p", { class: "strong" }, item.agreement || item.final_proposal),
        item.agreement && item.final_proposal
          ? h("p", { class: "small" }, t("minutes.final_proposal", { text: item.final_proposal }))
          : null,
        item.what_would_change_minds.length
          ? h("p", { class: "small muted" }, t("ui.minutes.would_change", { text: item.what_would_change_minds.join(" ") }))
          : null,
      ),
    ),
  );
}

function tasks(taskList) {
  if (!taskList.length) return null;
  return section("tasks",
    t("minutes.tasks"),
    h(
      "table",
      { class: "tasks" },
      h(
        "tbody",
        {},
        taskList.map((task) =>
          h(
            "tr",
            {},
            h("td", { class: "strong" }, task.description),
            h("td", {}, task.owner || "—"),
            h("td", { class: "muted" }, task.due_date || ""),
          ),
        ),
      ),
    ),
  );
}

/**
 * Every item's votes in one table: a row per speaker, a column per item. Under it,
 * speakers and the person as separate bars, never added together.
 */
function ballot(view, items) {
  const voteOf = (kind, voterId, itemId) =>
    view.votes.find((v) => v.voter_kind === kind && v.agenda_item_id === itemId && (!voterId || v.voter_id === voterId));
  const several = items.length > 1;
  const itemName = (item) => (several ? t("ui.room.item_number", { n: item.position }) : t("ui.minutes.vote"));
  return section("ballot",
    t("minutes.ballot"),
    h("p", { class: "small muted" }, t("ui.minutes.ballot_note")),
    h(
      "table",
      { class: "ballot" },
      h("thead", {}, h("tr", {}, h("th", {}), items.map((item) => h("th", { title: item.title }, itemName(item))))),
      h(
        "tbody",
        {},
        view.speakers.map((speaker) =>
          h(
            "tr",
            {},
            h("th", { scope: "row" }, speaker.name, speaker.title ? h("span", { class: "muted small" }, ` · ${speaker.title}`) : null),
            items.map((item) => {
              const vote = voteOf("speaker", speaker.id, item.id);
              return h("td", {}, vote ? voteLabel(vote.vote) : "—");
            }),
          ),
        ),
      ),
    ),
    h(
      "div",
      { class: "vote-bars" },
      items.map((item) => {
        const mine = voteOf("person", null, item.id);
        return [
          several ? h("div", { class: "label" }, t("minutes.item_heading", { position: item.position, title: item.title })) : null,
          voteBar(t("ui.minutes.group_speakers"), item.speaker_votes),
          voteBar(t("ui.minutes.group_you"), mine ? { [mine.vote]: 1 } : {}),
        ];
      }),
    ),
  );
}

/** A group's votes as one bar. Groups are never added together. */
function voteBar(label, counts) {
  const total = VOTE_ORDER.reduce((sum, key) => sum + (counts[key] ?? 0), 0);
  const parts = VOTE_ORDER.filter((key) => counts[key]);
  const text = total
    ? parts.map((key) => t(`ui.minutes.count_${key}_${counts[key] === 1 ? "one" : "many"}`, { n: counts[key] })).join(", ")
    : t("ui.minutes.no_vote_yet");
  return h(
    "div",
    { class: "vote-bar" },
    h("span", { class: "strong" }, label),
    h(
      "span",
      { class: "bar", "aria-hidden": "true" },
      parts.map((key) => h("span", { class: `segment vote-${key}`, style: `flex:${counts[key]}` })),
    ),
    h("span", { class: "small" }, text),
  );
}

function disagreements(view, payload) {
  const { secretary, items } = payload;
  const lines = [
    ...items.flatMap((item) =>
      item.objections.map((o) => t("minutes.objection", { name: speakerOf(view, o.profile_id).name, reason: o.reason })),
    ),
    ...secretary.dissents.map((d) => t("minutes.dissent", { name: speakerOf(view, d.profile_id).name, text: d.text })),
    ...secretary.disagreements,
  ];
  if (!lines.length) return null;
  return section("disagreements", t("minutes.disagreements"), list(lines));
}

function assumptions(lines) {
  if (!lines.length) return null;
  return section("assumptions", t("minutes.assumptions"), list(lines));
}

/** How much of the debate rests on code, documents, the person's data or assumptions. */
function backing(counts) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  if (!total) return null;
  return section("backing",
    t("ui.minutes.backing"),
    h(
      "ul",
      { class: "backing" },
      BASIS_ORDER.filter((key) => counts[key]).map((key) =>
        h(
          "li",
          {},
          h("span", {}, t(`evidence_basis.${key}`)),
          h("span", { class: "bar" }, h("span", { class: `segment basis-${key}`, style: `width:${(100 * counts[key]) / total}%` })),
          h("span", { class: "small muted" }, String(counts[key])),
        ),
      ),
    ),
    h("p", { class: "small muted" }, t("minutes.agents_note")),
  );
}

/** `kind` places the section in the two-column layout of wide screens. */
function section(kind, title, ...children) {
  return h("section", { class: `minutes-section section-${kind}` }, h("h2", {}, title), children);
}

function list(lines) {
  return h("ul", {}, lines.map((line) => h("li", {}, line)));
}
