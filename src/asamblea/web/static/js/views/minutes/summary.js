// The minutes as the person reads them: the result first, then agreements,
// tasks, votes, disagreements and what they rest on. Built from the minutes'
// data, not from their text. The full text stays one click away.
import { speakerOf } from "../../components.js";
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";
import { asSentences, list, section } from "./parts.js";
import { contribution, findings } from "./findings.js";
import { ballot } from "./ballot.js";
import { effortBlock } from "./effort.js";

const CONFIDENCE_COLOUR = { high: "support", medium: "qualify", low: "rebut" };

const VERDICT_COLOUR = { holds: "support", holds_with_conditions: "support", holds_amended: "qualify", does_not_hold: "rebut", undecided: "qualify" };

/** An agreement on an amended text says so: it is not an agreement on the first one. */
function outcomeLabel(item) {
  if (item.outcome === "agreement" && item.incorporated?.length) return t("outcomes.agreement_amended");
  return t(`outcomes.${item.outcome}`);
}

const BASIS_ORDER = ["code", "document", "person", "web", "general_knowledge", "assumption"];

export function minutesSummary(view, minutes) {
  const { secretary, items, reading, read_only: readOnly } = minutes.payload;
  // What it takes to decide first; what it rests on is folded below, as in the Markdown.
  const detail = [
    readOnly ? null : readingBlock(reading, readOnly),
    findings(view, minutes.payload.findings, readOnly),
    assumptions(secretary.assumptions_to_check),
    alternatives(view, items),
    readOnly ? null : contribution(view, minutes.payload.contribution, Boolean(reading), minutes.payload.findings),
    speakersBlock(view, minutes.payload.speakers_contribution),
    backing(minutes.payload.evidence_basis),
    uncited(minutes.payload.uncited_files),
  ].filter(Boolean);
  return [
    resultCard(view, minutes.payload),
    attentionBlock(minutes.attention),
    readOnly ? readingBlock(reading, readOnly) : null, // Alone, its order of work is the plan.
    secretary.idea ? ideaBlock(secretary.idea) : null,
    secretary.options?.length ? optionsBlock(secretary.options, secretary.recommended) : null,
    agreements(view, items),
    tasks(view, secretary.tasks),
    // With the reading alone, no speaker voted.
    readOnly ? null : ballot(view, items),
    disagreements(view, minutes.payload),
    effortBlock(view, minutes.payload.effort),
    detail.length
      ? h(
          "details",
          { class: "annex", open: annexOpen, onToggle: (event) => (annexOpen = event.target.open) },
          h("summary", {}, h("strong", {}, t("minutes.annex")), h("span", { class: "small muted" }, " ", t("minutes.annex_note"))),
          detail,
        )
      : null,
  ];
}

// Whether the person opened the annex: kept while the screen redraws (a vote, a correction).
let annexOpen = false;

/** The first sentence, as a headline, and the rest. A dot inside a word (notifications.py) does not end it. */
function splitHeadline(text) {
  const match = text.trim().match(/^(.+?[.!?])\s+(\S[\s\S]*)$/);
  return match ? [match[1], match[2]] : [text.trim(), ""];
}

function resultCard(view, payload) {
  const { secretary, items } = payload;
  const colour = CONFIDENCE_COLOUR[secretary.confidence] ?? "qualify";
  const [headline, rest] = splitHeadline(secretary.summary ?? "");
  return h(
    "section",
    { class: "result-card" },
    // From the call log, as in the Markdown minutes: it holds even if the connection is removed.
    payload.is_demo ? h("p", { class: "small muted" }, t("minutes.demo_warning")) : null,
    h("h1", {}, headline),
    rest ? h("p", { class: "lead" }, rest) : null,
    answers(items),
    items.map(decisionAsTaken),
    secretary.options?.length ? null : finalProposals(items, payload.read_only),
    h(
      "div",
      { class: `confidence tone-${colour}` },
      h("strong", {}, t("ui.minutes.confidence", { level: t(`confidence.${secretary.confidence}`) })),
      secretary.confidence_reason ? h("span", {}, " ", secretary.confidence_reason) : null,
    ),
    view.spending?.calls ? spendingLine(view.spending) : null,
  );
}

/**
 * When validating a decision: whether it holds as it was taken, the decision itself and
 * what would fail if it stayed so. The vote is on the final text, which may differ.
 */
function decisionAsTaken(item) {
  if (!item.verdict) return null;
  return h(
    "div",
    { class: `verdict tone-${VERDICT_COLOUR[item.verdict] ?? "qualify"}` },
    h("div", { class: "label" }, t("minutes.decision_as_taken"), " · ", t("minutes.item_heading", { position: item.position, title: item.title })),
    h("strong", {}, t(`verdicts.${item.verdict}`)),
    h("blockquote", {}, item.original_proposal),
    item.fails_if_unchanged?.length
      ? [h("div", { class: "label" }, t("minutes.fails_if_unchanged")), list(item.fails_if_unchanged)]
      : null,
  );
}

/** What was agreed as a reply to what the person raised. Older minutes do not have it. */
function answers(items) {
  const several = items.length > 1;
  return items
    .filter((item) => item.answer)
    .map((item) =>
      h(
        "p",
        {},
        several ? h("strong", {}, t("ui.room.item_number", { n: item.position }), " ") : null,
        t("minutes.answer", { answer: item.answer }),
      ),
    );
}

function finalProposals(items, readOnly) {
  if (!items.length) return null;
  const several = items.length > 1;
  // When a decision was amended, say plainly that the vote was on the new text.
  const changed = items.some((item) => item.verdict && item.final_proposal !== item.original_proposal);
  return h(
    "div",
    { class: "final-proposal" },
    h("div", { class: "label" }, t(changed ? "ui.minutes.voted_text" : "ui.minutes.final_proposal")),
    items.map((item) =>
      h(
        "div",
        { class: "proposal-text" },
        several ? h("strong", {}, t("ui.room.item_number", { n: item.position }), " ") : null,
        asSentences(item.final_proposal),
        item.incorporated.length
          ? h("span", { class: "small muted" }, " ", t("ui.minutes.amended", { count: item.incorporated.length }))
          : readOnly ? null : h("span", { class: "small muted" }, " ", t("ui.minutes.unchanged")),
      ),
    ),
  );
}

/** The deep reading the review started with, and whether the assembly put it to the test. */
function readingBlock(read, readOnly) {
  if (!read) return null;
  const verdicts = (read.verdicts ?? []).filter((v) => v.verdict);
  return section(
    "reading",
    t("minutes.reading"),
    h("p", { class: readOnly ? "notice warning" : "small muted" }, t(readOnly ? "minutes.reading_alone" : "minutes.reading_debated")),
    readOnly ? null : h("p", {}, read.summary),
    readOnly || !verdicts.length
      ? null
      : list(verdicts.map((v) => `${t("minutes.item_short", { position: v.item })}: ${v.verdict}`)),
    read.plan?.length
      ? [
          h("div", { class: "label small" }, t("minutes.reading_plan")),
          h("ol", {}, read.plan.map((step) => h("li", {}, step.step, step.effort ? ` (${step.effort})` : null))),
        ]
      : null,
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

/** Exploring options: each way to do it beside the others, and the one the debate favours. */
function optionsBlock(options, recommended) {
  const cells = ["cost", "risk", "time"];
  const backed = options.some((o) => o.backed_by?.length);
  return section("options",
    t("minutes.options"),
    h(
      "div",
      { class: "table-scroll" },
      h(
        "table",
        { class: "options-table" },
        h("thead", {}, h("tr", {}, ["name", ...cells, ...(backed ? ["backed_by"] : [])].map((k) => h("th", {}, t(`minutes.option_${k}`))))),
        h(
          "tbody",
          {},
          options.map((o) =>
            h(
              "tr",
              {},
              h("td", {}, h("strong", {}, o.name), o.what ? h("div", { class: "small muted" }, o.what) : null),
              // The label is what a narrow screen shows instead of the column heading.
              cells.map((k) => h("td", { "data-label": t(`minutes.option_${k}`) }, o[k] || "")),
              backed
                ? h("td", { "data-label": t("minutes.option_backed_by") }, (o.backed_by ?? []).join(", "))
                : null,
            ),
          ),
        ),
      ),
    ),
    recommended ? [h("div", { class: "label" }, t("minutes.option_recommended")), h("p", {}, recommended)] : null,
  );
}

function agreements(view, items) {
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
          h("span", { class: `badge outcome-${item.outcome}` }, outcomeLabel(item)),
        ),
        h("p", {}, item.agreement || item.final_proposal),
        item.incorporated.length
          ? h("ol", { class: "alternatives" }, item.incorporated.map((a) => amendmentEntry(view, item, a)))
          : null,
        item.what_would_change_minds.length
          ? h(
              "details",
              { class: "small" },
              h("summary", {}, t("ui.minutes.would_change", { count: item.what_would_change_minds.length })),
              list(item.what_would_change_minds),
            )
          : null,
      ),
    ),
  );
}

function tasks(view, taskList) {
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
            // The secretary may name the owner by id; approved minutes from before keep it so.
            h("td", {}, task.owner ? speakerOf(view, task.owner).name : "—"),
            h("td", { class: "muted" }, task.due_date || ""),
          ),
        ),
      ),
    ),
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

/** What one speaker brought of their own, as the Markdown minutes say it. */
function speakerLine(entry) {
  if (entry.nothing_own) return t("minutes.speaker_nothing_own");
  const parts = [];
  if (entry.findings_raised.length) parts.push(t("minutes.speaker_findings", { numbers: entry.findings_raised.join(", ") }));
  if (entry.amendments.length) {
    parts.push(t("minutes.speaker_amendments", {
      numbers: entry.amendments.join(", "),
      incorporated: entry.amendments_incorporated.length,
    }));
  }
  if (entry.only_checker_of.length) parts.push(t("minutes.speaker_only_checker", { numbers: entry.only_checker_of.join(", ") }));
  if (entry.own_places) parts.push(t("minutes.speaker_own_places", { count: entry.own_places }));
  if (entry.dissents) parts.push(t("minutes.speaker_dissents", { count: entry.dissents }));
  return `${parts.join("; ")}.`;
}

/** Only what the person should look at; the engine writes the sentences, as in the Markdown. */
function attentionBlock(items) {
  if (!items?.length) return null;
  return section(
    "attention",
    t("minutes.attention"),
    h(
      "ul",
      { class: "tiles" },
      items.map((item) =>
        h("li", { class: `tile tile-${item.kind}`, title: item.text }, h("strong", {}, item.figure), h("span", {}, tn(`ui.minutes.attention_${item.kind}`, item.count ?? 2))),
      ),
    ),
    h("details", {}, h("summary", {}, t("ui.minutes.attention_detail")), h("p", { class: "small muted" }, t("minutes.attention_note")), list(items.map((item) => item.text))),
  );
}

/** Shown only when it says something: someone brought nothing of their own, or two overlapped. */
function speakersBlock(view, brought) {
  if (!brought?.spoke) return null;
  if (!brought.overlaps.length && !brought.speakers.some((entry) => entry.nothing_own)) return null;
  const name = (id) => speakerOf(view, id).name;
  return section(
    "speakers",
    t("minutes.speakers_brought"),
    h("p", { class: "small muted" }, t("minutes.speakers_note")),
    h(
      "ul",
      {},
      brought.speakers.map((entry) =>
        h("li", { class: entry.nothing_own ? "nothing-own" : null }, h("strong", {}, name(entry.profile_id)), ": ", speakerLine(entry)),
      ),
    ),
  );
}

const MAX_UNCITED_LISTED = 25;

/** Files sent that nothing cites: where the review leaves no trace. */
function uncited(files) {
  if (!files?.length) return null;
  const rest = files.length - MAX_UNCITED_LISTED;
  return section(
    "uncited",
    t("minutes.uncited"),
    h("p", { class: "small muted" }, t("minutes.uncited_note")),
    h(
      "ul",
      { class: "small" },
      files.slice(0, MAX_UNCITED_LISTED).map((path) => h("li", {}, h("code", {}, path))),
      rest > 0 ? h("li", {}, t("minutes.uncited_more", { count: rest })) : null,
    ),
  );
}

function assumptions(lines) {
  if (!lines.length) return null;
  return section("assumptions", t("minutes.assumptions"), list(lines));
}

/** Amendments that stayed out of the final text, folded: who wanted them and who did not. */
function alternatives(view, items) {
  const left = items.flatMap((item) => item.alternatives.map((a) => ({ item, a })));
  if (!left.length) return null;
  return section("alternatives",
    t("minutes.alternatives"),
    h(
      "details",
      {},
      h("summary", {}, tn("ui.minutes.alternatives_count", left.length, { count: left.length })),
      h(
        "ol",
        { class: "alternatives" },
        left.map(({ item, a }) => amendmentEntry(view, item, a)),
      ),
    ),
  );
}

/** One amendment: whose it is, what it said, what became of it and who backed it. */
function amendmentEntry(view, item, a) {
  const names = (ids) => ids.map((id) => speakerOf(view, id).name).join(", ");
  const head = { number: a.number ?? a.id, item: item.position, name: speakerOf(view, a.proposer_id).name };
  return h(
    "li",
    {},
    h(
      "div",
      { class: "small muted" },
      a.status === "incorporated"
        ? t("ui.minutes.incorporated_head", head)
        : t("ui.minutes.alternative_head", { ...head, why: t(`amendment_resolution.${a.resolution ?? "not_debated"}`) }),
    ),
    h("p", {}, a.new_text),
    a.effort ? h("div", { class: "small" }, t("minutes.amendment_effort", { effort: a.effort })) : null,
    a.supported_by?.length ? h("div", { class: "small" }, t("minutes.supported_by", { names: names(a.supported_by) })) : null,
    a.objected_by?.length ? h("div", { class: "small" }, t("minutes.objected_by", { names: names(a.objected_by) })) : null,
  );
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

/** Calls, tokens, time and model, from the call log. */
function spendingLine(spending) {
  // Written as the interface writes numbers: 1,5 in Spanish.
  const decimal = (n, digits) => n.toFixed(digits).replace(".", t("numbers.decimal_separator"));
  const thousands = (n) => decimal(n / 1000, n >= 1000 ? 0 : 1);
  // Calls and time first: with a subscription that is what is spent. Tokens reread from
  // the cache cost far less, so they go apart.
  const cached = spending.cache_read_tokens ?? 0;
  const lead = [tn("ui.minutes.spending", spending.calls, { calls: spending.calls, minutes: spending.minutes })];
  if (spending.cost !== null && spending.cost !== undefined) lead.push(t("minutes.spending_cost", { cost: decimal(spending.cost, 2) }));
  const detail = [
    t("minutes.spending_tokens", {
      read: thousands(Math.max(spending.input_tokens - cached, 0)),
      written: thousands(spending.output_tokens),
    }),
  ];
  if (cached) detail.push(t("minutes.spending_cached", { cached: thousands(cached) }));
  detail.push(...spending.models);
  return h(
    "p",
    { class: "spending small" },
    h("strong", {}, t("ui.minutes.spending_title")),
    " ",
    lead.join(" · "),
    h("span", { class: "muted" }, " · ", detail.join(" · ")),
  );
}
