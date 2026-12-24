// The vote in the minutes: who voted what on each item, and the text they voted on.
import { isExploring, voteLabel } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";
import { asSentences, section } from "./parts.js";

const VOTE_ORDER = ["for", "abstain", "against"];

export function votedText(item, exploring = false) {
  if (!item?.final_proposal) return null;
  return h(
    "div",
    { class: "voted-text" },
    h("div", { class: "label" }, t(exploring ? "minutes.options_on_table" : "minutes.text_voted")),
    h("blockquote", { tabindex: "0" }, asSentences(item.final_proposal)),
  );
}

/**
 * Every item's votes in one table: a row per speaker, a column per item. Under it,
 * speakers and the person as separate bars, never added together.
 */
export function ballot(view, items) {
  const voteOf = (kind, voterId, itemId) =>
    view.votes.find((v) => v.voter_kind === kind && v.agenda_item_id === itemId && (!voterId || v.voter_id === voterId));
  const several = items.length > 1;
  const exploring = isExploring(view);
  const itemName = (item) =>
    several ? t("ui.room.item_number", { n: item.position }) : t(exploring ? "ui.minutes.would_choose" : "ui.minutes.vote");
  return section("ballot",
    t(exploring ? "minutes.preferences" : "minutes.ballot"),
    h("p", { class: "small muted" }, t(exploring ? "minutes.preferences_note" : "ui.minutes.ballot_note")),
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
              const wanted = item.votes.find((v) => v.voter_id === speaker.id)?.preferred ?? [];
              if (exploring) {
                return h("td", {}, vote ? h("strong", {}, vote.prefers || t("minutes.prefers_none")) : "—",
                  vote?.reason ? h("span", { class: "small muted preferred" }, vote.reason) : null);
              }
              return h(
                "td",
                {},
                // Once the assembly voted, a speaker without a vote did not vote: said, not a dash.
                vote ? voteLabel(vote.vote) : item.not_voted?.includes(speaker.id) ? h("span", { class: "small muted" }, t("ui.minutes.did_not_vote")) : "—",
                wanted.length
                  ? h("span", { class: "small muted preferred" }, t("ui.minutes.preferred", { numbers: wanted.join(", ") }))
                  : null,
              );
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
          exploring ? null : voteBar(t("ui.minutes.group_speakers"), item.speaker_votes),
          exploring ? null : voteBar(t("ui.minutes.group_you"), mine ? { [mine.vote]: 1 } : {}),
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
