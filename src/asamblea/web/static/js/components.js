// Pieces shared by several screens.
import { h } from "./dom.js";
import { icon } from "./icons.js";
import { t } from "./texts.js";

// Flat colours for the placeholder faces (the comic faces arrive in phase 8).
const FACE_COLOURS = ["#F4B860", "#8EC5E8", "#F29E8E", "#A7D49B", "#C9A7E8", "#F2D16B", "#9AD0C2", "#E8A7C9"];

function hash(text) {
  let value = 0;
  for (const char of text) value = (value * 31 + char.codePointAt(0)) >>> 0;
  return value;
}

export function initials(name) {
  const words = name.replace(/\(.*?\)/g, "").split(/\s+/).filter((w) => w.length > 2 || /^[A-Z]/.test(w));
  return (words.slice(0, 2).map((w) => w[0]).join("") || name.slice(0, 2)).toUpperCase();
}

/** Placeholder face: initials on a colour taken from the profile id. Not sent to any model. */
export function avatar(speaker, { size = 64, mood = null } = {}) {
  return h(
    "span",
    {
      class: `avatar${mood ? ` mood-${mood}` : ""}`,
      style: `--size:${size}px;--face:${FACE_COLOURS[hash(speaker.id) % FACE_COLOURS.length]}`,
      "aria-hidden": "true",
    },
    initials(speaker.name),
  );
}

/** Supports, qualifies or rebuts: colour, icon and text together. */
export function stanceBadge(stance, targetName = null) {
  const label = t(`stances.${stance}`);
  return h(
    "span",
    { class: `badge stance-${stance}` },
    icon(stance, 15),
    targetName ? `${label} ${t("ui.room.answers", { name: targetName })}` : label,
  );
}

export function citationBadge(status) {
  if (!status) return null;
  const names = { verified: "check", found_elsewhere: "question", not_found: "cross", assumption: "question" };
  return h("span", { class: `badge citation-${status}` }, icon(names[status], 14), t(`citation_status.${status}`));
}

export function evidenceLine(evidence) {
  const where = [evidence.path, evidence.line ?? evidence.section].filter(Boolean).join(":");
  return h(
    "li",
    { class: "evidence" },
    h("span", { class: "evidence-basis" }, t(`evidence_basis.${evidence.basis}`)),
    where ? h("code", {}, where) : null,
    evidence.quote ? h("q", {}, evidence.quote) : null,
    citationBadge(evidence.check_status),
  );
}

export function voteLabel(vote) {
  const names = { for: "support", against: "rebut", abstain: "qualify" };
  return h("span", { class: `badge vote-${vote}` }, icon(names[vote], 14), t(`votes.${vote}`));
}

/** One statement: what a speaker said on each agenda item. */
export function statementCard(view, statement) {
  const speaker = view.speakers.find((s) => s.id === statement.profile_id) || { id: "?", name: "?" };
  const nameOf = (id) => view.speakers.find((s) => s.id === id)?.name || id;
  const multipleItems = view.items.length > 1;
  const main = statement.stances[0];
  return h(
    "article",
    { class: "statement", id: `statement-${statement.id}` },
    avatar(speaker, { size: 46, mood: main?.stance }),
    h(
      "div",
      { class: "statement-body" },
      h(
        "header",
        {},
        h("strong", {}, speaker.name),
        h(
          "span",
          { class: "muted" },
          statement.round === 0 ? t("ui.room.report") : t("ui.room.round", { n: statement.round }),
        ),
      ),
      statement.stances.map((stance) => {
        const item = view.items.find((i) => i.id === stance.agenda_item_id);
        const vote = view.votes.find(
          (v) =>
            v.voter_kind === "speaker" &&
            v.voter_id === statement.profile_id &&
            v.agenda_item_id === stance.agenda_item_id &&
            statement.round === view.rounds_planned,
        );
        return h(
          "section",
          { class: "stance" },
          multipleItems && item ? h("div", { class: "muted small" }, t("ui.room.item_number", { n: item.position })) : null,
          h("p", {}, stance.reason),
          h(
            "div",
            { class: "badges" },
            stanceBadge(stance.stance, stance.target ? nameOf(stance.target) : null),
            vote ? voteLabel(vote.vote) : null,
          ),
          stance.changed_position && stance.convinced_by
            ? h("p", { class: "small" }, t("ui.room.changed_position", { by: stance.convinced_by }))
            : null,
          stance.amendment
            ? h(
                "p",
                { class: "small amendment" },
                t("ui.room.amendment", { old: stance.amendment.old_text, new: stance.amendment.new_text }),
              )
            : null,
          stance.risks?.length
            ? h("ul", { class: "small risks" }, stance.risks.map((r) => h("li", {}, r)))
            : null,
          stance.evidence.length ? h("ul", { class: "evidence-list" }, stance.evidence.map(evidenceLine)) : null,
        );
      }),
    ),
  );
}

export function errorBox(error, onRetry) {
  return h(
    "div",
    { class: "notice error", role: "alert" },
    h("span", {}, error?.message || t("ui.common.error")),
    onRetry ? h("button", { type: "button", class: "link", onClick: onRetry }, t("ui.common.retry")) : null,
  );
}

/** Wraps an async action so buttons show errors instead of failing silently. */
export async function attempt(action, onError) {
  try {
    return await action();
  } catch (error) {
    onError(error);
    return undefined;
  }
}
