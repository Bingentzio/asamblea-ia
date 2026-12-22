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

function initials(name) {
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

function citationBadge(status) {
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

/** The speaker with that id; a placeholder if they are not in the review any more. */
export function speakerOf(view, id) {
  return view.speakers.find((s) => s.id === id) ?? { id, name: id };
}

export function errorBox(error, onRetry) {
  return h(
    "div",
    { class: "notice error", role: "alert" },
    h("span", {}, error?.message || t("ui.common.error")),
    onRetry ? h("button", { type: "button", class: "link", onClick: onRetry }, t("ui.common.retry")) : null,
  );
}
