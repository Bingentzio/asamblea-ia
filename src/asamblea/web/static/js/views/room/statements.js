// Below the room: every statement, grouped by round. Each round is folded so the
// room fits on the screen; while the debate goes on, the round in progress is open.
// What the person opens or closes is remembered in `folds` across redraws.
import { avatar, evidenceLine, speakerOf, stanceBadge, voteLabel, isExploring, preferenceLabel } from "../../components.js";
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";

export function statementsList(view, folds) {
  if (!view.statements.length) return null;
  const rounds = [...new Set(view.statements.map((s) => s.round))];
  const latest = rounds.at(-1);
  return h(
    "section",
    { class: "statements" },
    h("h2", {}, t("ui.room.statements")),
    rounds.map((round) => {
      const said = view.statements.filter((s) => s.round === round);
      return h(
        "details",
        {
          class: "round",
          open: folds.get(round) ?? (view.is_running && round === latest),
        },
        // Only the person's clicks are remembered: drawing a round open is not a choice.
        h(
          "summary",
          { onClick: (event) => folds.set(round, !event.currentTarget.parentElement.open) },
          h("strong", {}, roundTitle(round)),
          " ",
          h("span", { class: "muted" }, tn("ui.room.statement_count", said.length, { n: said.length })),
        ),
        said.map((s) => statementCard(view, s)),
      );
    }),
  );
}

const roundTitle = (round) => (round === 0 ? t("ui.room.phase_initial_reports") : t("ui.room.round", { n: round }));

/** What one speaker said in one round, on each agenda item. */
function statementCard(view, statement) {
  const speaker = speakerOf(view, statement.profile_id);
  return h(
    "article",
    { class: "statement", id: `statement-${statement.id}` },
    avatar(speaker, { size: 46, mood: statement.stances[0]?.stance }),
    h(
      "div",
      { class: "statement-body" },
      h(
        "header",
        {},
        h("strong", {}, speaker.name),
        speaker.title ? h("span", { class: "muted" }, speaker.title) : null,
      ),
      statement.stances.map((stance) => stanceBlock(view, statement, stance)),
      (statement.findings ?? []).map((stance) => findingStance(view, statement, stance)),
    ),
  );
}

/** One stance: what was said on one item, with its badges, amendment and evidence. */
export function stanceBlock(view, statement, stance) {
  const item = view.items.find((i) => i.id === stance.agenda_item_id);
  const target = stance.target ? speakerOf(view, stance.target).name : null;
  return h(
    "section",
    { class: "stance" },
    view.items.length > 1 && item ? h("div", { class: "muted small" }, t("ui.room.item_number", { n: item.position })) : null,
    h("p", {}, stance.reason),
    h("div", { class: "badges" }, stanceBadge(stance.stance, target), voteIn(view, statement, stance)),
    stance.changed_position && stance.convinced_by
      ? h("p", { class: "small" }, t("ui.room.changed_position", { by: stance.convinced_by }))
      : null,
    stance.amendment_left_out
      ? h("p", { class: "small muted amendment-left-out" }, t("ui.room.amendment_left_out"))
      : null,
    stance.amendment
      ? h(
          "p",
          { class: "small amendment" },
          t(stance.amendment.old_text ? "ui.room.amendment" : "ui.room.addition", {
            old: stance.amendment.old_text,
            new: stance.amendment.new_text,
          }),
          stance.amendment.effort ? ` ${t("ui.room.amendment_effort", { effort: stance.amendment.effort })}` : null,
        )
      : null,
    stance.risks?.length ? h("ul", { class: "small risks" }, stance.risks.map((risk) => h("li", {}, risk))) : null,
    stance.evidence.length ? h("ul", { class: "evidence-list" }, stance.evidence.map(evidenceLine)) : null,
  );
}

/** What a speaker says about a finding: confirms, qualifies or rebuts it, or raises it. */
function findingStance(view, statement, stance) {
  const finding = view.findings?.find((f) => f.number === stance.finding);
  const raised = finding && finding.round === statement.round && finding.raised_by.includes(statement.profile_id);
  return h(
    "section",
    { class: "stance on-finding" },
    h(
      "div",
      { class: "muted small" },
      h("a", { href: `#finding-${stance.finding}`, onClick: (event) => showFinding(event, stance.finding) },
        t(raised ? "ui.room.raises_finding" : "ui.room.on_finding", { n: stance.finding })),
    ),
    stance.reason ? h("p", {}, stance.reason) : null,
    raised ? null : h("div", { class: "badges" }, stanceBadge(stance.stance)),
    stance.evidence.length ? h("ul", { class: "evidence-list" }, stance.evidence.map(evidenceLine)) : null,
  );
}

/** The address of the page says which screen is shown, so a link inside it only scrolls. */
function showFinding(event, number) {
  event.preventDefault();
  const row = document.getElementById(`finding-${number}`);
  if (!row) return;
  const fold = row.closest("details");
  if (fold && !fold.open) fold.querySelector("summary").click();
  row.scrollIntoView({ behavior: "smooth", block: "center" });
}

/** Speakers vote in the last planned round, so the vote is shown with that statement. */
function voteIn(view, statement, stance) {
  if (statement.round !== view.rounds_planned) return null;
  const vote = view.votes.find(
    (v) =>
      v.voter_kind === "speaker" && v.voter_id === statement.profile_id && v.agenda_item_id === stance.agenda_item_id,
  );
  if (!vote) return null;
  return isExploring(view) ? preferenceLabel(vote) : voteLabel(vote.vote);
}
