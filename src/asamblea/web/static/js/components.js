// Pieces shared by several screens.
import { h } from "./dom.js";
import { faceSvg } from "./faces.js";
import { icon } from "./icons.js";
import { t } from "./texts.js";

/** A participant's comic face; its expression follows whether they support, qualify or rebut. */
export function avatar(speaker, { size = 64, mood = null } = {}) {
  return h(
    "span",
    { class: `avatar${mood ? ` mood-${mood}` : ""}`, style: `--size:${size}px`, "aria-hidden": "true" },
    faceSvg(speaker.face_seed ?? speaker.id, mood),
  );
}

/**
 * A participant: face, name and short role. Pointing at it or tapping it (it takes
 * the focus) opens their card: what they are, what worries them and what they review.
 * `extra` goes under the name, such as their stance in the room.
 */
export function person(speaker, { size = 64, mood = null, extra = null, label = null } = {}) {
  return h(
    "span",
    { class: "participant", tabindex: "0", "aria-label": `${speaker.name}${speaker.title ? `, ${speaker.title}` : ""}` },
    avatar(speaker, { size, mood }),
    h("span", { class: "participant-name" }, label ?? speaker.name),
    speaker.title ? h("span", { class: "participant-title" }, speaker.title) : null,
    extra,
    personCard(speaker),
  );
}

function personCard(speaker) {
  if (!speaker.role && !speaker.concerns) return null;
  const focus = speaker.review_focus ?? [];
  return h(
    "span",
    { class: "participant-card", role: "tooltip" },
    h("strong", {}, [speaker.name, speaker.title].filter(Boolean).join(" · ")),
    speaker.role ? h("span", {}, speaker.role) : null,
    speaker.concerns ? h("span", {}, h("b", {}, t("ui.person.concerns")), " ", speaker.concerns) : null,
    focus.length
      ? h("span", {}, h("b", {}, t("ui.person.reviews")), h("ul", {}, focus.map((item) => h("li", {}, item))))
      : null,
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
