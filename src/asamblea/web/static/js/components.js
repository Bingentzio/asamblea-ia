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
    faceSvg(speaker.face_seed ?? speaker.id, mood, speaker.face_style ?? ""),
  );
}

/**
 * A participant: face, name and short role. Pointing at it or tapping it (it takes
 * the focus) shows their card: what they are, what worries them and what they review.
 * `extra` goes under the name, such as their stance in the room.
 */
export function person(speaker, { size = 64, mood = null, extra = null } = {}) {
  const show = (event) => showCard(event.currentTarget, speaker);
  return h(
    "span",
    {
      class: "participant",
      tabindex: "0",
      "aria-label": `${speaker.name}${speaker.title ? `, ${speaker.title}` : ""}`,
      onMouseEnter: show,
      onFocus: show,
      onMouseLeave: hideCard,
      onBlur: hideCard,
    },
    avatar(speaker, { size, mood }),
    h("span", { class: "participant-name" }, speaker.name),
    speaker.title ? h("span", { class: "participant-title" }, speaker.title) : null,
    extra,
  );
}

// One floating card for the whole page. It takes no room in the page: it is placed
// beside the face, above it if there is no room below, and always inside the window.
let card = null;
const GAP = 8;

function showCard(anchor, speaker) {
  if (!speaker.role && !speaker.concerns) return;
  if (!card) {
    card = h("div", { class: "participant-card", role: "tooltip", id: "participant-card" });
    document.body.append(card);
    window.addEventListener("scroll", hideCard, { passive: true });
    window.addEventListener("hashchange", hideCard);
  }
  card.replaceChildren(...cardContent(speaker));
  card.style.visibility = "hidden";
  card.hidden = false;
  const box = anchor.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = card;
  const below = box.bottom + GAP;
  const top = below + height <= innerHeight - GAP ? below : Math.max(GAP, box.top - GAP - height);
  const left = Math.min(Math.max(GAP, box.left + box.width / 2 - width / 2), innerWidth - width - GAP);
  card.style.top = `${top}px`;
  card.style.left = `${left}px`;
  card.style.visibility = "";
  anchor.setAttribute("aria-describedby", card.id);
  // Screens redraw while the pointer rests on a face: the card goes with its face.
  const follow = () => {
    if (card.hidden) return;
    if (anchor.isConnected) requestAnimationFrame(follow);
    else hideCard();
  };
  requestAnimationFrame(follow);
}

function hideCard() {
  if (card) card.hidden = true;
}

/** What a profile reads, and whether it searches the internet: "Solo la pregunta · Busca en internet". */
export function readsLabel(profile, short = false) {
  const words = short ? "reads_short" : "reads";
  const reads = profile.reads ?? ["all"];
  const kinds = reads.includes("all") ? ["all"] : reads.length ? reads : ["question"];
  const parts = kinds.map((kind) => t(`${words}.${kind}`));
  if (profile.web) parts.push(t(`${words}.web`));
  return parts.join(short ? " · " : ", ");
}

/** The Claude model a participant speaks with, as people say it: "Sonnet", "claude-opus-5-5". */
export function modelName(model) {
  if (!model) return t("ui.person.model_of_connection");
  return ["opus", "sonnet", "haiku"].includes(model) ? t(`ui.connections.models.${model}`) : model;
}

function cardContent(speaker) {
  const focus = speaker.review_focus ?? [];
  return [
    h(
      "div",
      { class: "card-head" },
      avatar(speaker, { size: 40 }),
      h("div", {}, h("strong", {}, speaker.name), speaker.title ? h("div", { class: "muted small" }, speaker.title) : null),
    ),
    speaker.role ? h("p", {}, speaker.role) : null,
    speaker.concerns ? h("p", {}, h("b", {}, t("ui.person.concerns")), " ", speaker.concerns) : null,
    focus.length ? h("div", {}, h("b", {}, t("ui.person.reviews")), h("ul", {}, focus.map((item) => h("li", {}, item)))) : null,
    h("p", { class: "small muted" }, h("b", {}, t("ui.person.reads")), " ", readsLabel(speaker)),
    h("p", { class: "small muted" }, h("b", {}, t("ui.person.model")), " ", modelName(speaker.model)),
  ];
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
  const names = { verified: "check", found_elsewhere: "question", not_found: "cross", assumption: "question", unchecked: "question" };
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

/** Exploring options nobody votes: each speaker says which option they would choose. */
export const isExploring = (view) => view.review_type === "explore_options";

export function preferenceLabel(vote) {
  return h("span", { class: "badge preference" }, t("minutes.prefers", { option: vote.prefers || t("minutes.prefers_none") }));
}

export function voteLabel(vote) {
  const names = { for: "support", against: "rebut", abstain: "qualify" };
  return h("span", { class: `badge vote-${vote}` }, icon(names[vote], 14), t(`votes.${vote}`));
}

/** The way to the debate map, once someone has answered someone (after the initial reports). */
export function mapLink(view) {
  if (!view.statements.some((s) => s.round > 0)) return null;
  return h("a", { href: `#/revision/${view.id}/mapa`, class: "button secondary" }, t("ui.map.open"));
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

/** A button that looks like a link: for small actions beside a heading. */
export function linkButton(label, onClick) {
  return h("button", { type: "button", class: "link", onClick }, label);
}


// --- profile cards: the same in Participants and when choosing who debates ---------------

/** Lower case and without accents, to search "inaki" and find "Iñaki". */
export function fold(text) {
  return String(text ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** Alphabetical, by name, as people read it. */
export function byName(a, b) {
  return a.name.localeCompare(b.name, "es", { sensitivity: "base" });
}

/** One profile: face, name, role and what it uses. "on" when chosen; "helps" if it has a missing viewpoint. */
export function profileCard(p, { on = false, helps = false, onClick }) {
  const classes = ["catalogue-card", on ? "on" : "", helps ? "helps" : ""].filter(Boolean).join(" ");
  return h(
    "li",
    { "data-search": fold(`${p.name} ${p.title ?? ""}`), "data-id": p.id },
    h(
      "button",
      { type: "button", class: classes, "aria-pressed": String(on), title: p.role || null, onClick },
      avatar(p, { size: 58 }),
      h(
        "span",
        { class: "catalogue-text" },
        h("strong", {}, p.name, p.is_builtin ? null : h("span", { class: "yours-tag" }, t("ui.participants.yours"))),
        h("span", { class: "small muted" }, p.title || t(`categories.${p.category}`)),
        h("span", { class: "small model-tag" }, modelName(p.model), h("span", { class: "reads-tag" }, ` · ${readsLabel(p, true)}`)),
      ),
    ),
  );
}

/** Hides the cards of a list whose name and role do not contain the query. */
export function filterCards(list, query) {
  const wanted = fold(query.trim());
  let shown = 0;
  for (const item of list.querySelectorAll("li[data-search]")) {
    item.hidden = Boolean(wanted) && !item.dataset.search.includes(wanted);
    if (!item.hidden) shown += 1;
  }
  return shown;
}

/** Search by name or role. It filters in place, without redrawing, so typing keeps the focus. */
export function profileSearch(query, onQuery) {
  return h("input", {
    type: "search",
    class: "profile-search",
    value: query,
    placeholder: t("ui.picker.search"),
    "aria-label": t("ui.picker.search"),
    onInput: (event) => onQuery(event.target.value),
  });
}

/**
 * The search box and the category chips over a list of profiles, the same in the
 * catalogue and in the dialog to choose speakers. `categories` starts with "all".
 */
export function profileFilters({ query, onQuery, categories, current, label, onChoose }) {
  return h(
    "div",
    { class: "picker-filters" },
    profileSearch(query, onQuery),
    h(
      "div",
      { class: "chips compact-chips", role: "group", "aria-label": label },
      categories.map((key) =>
        h(
          "button",
          {
            type: "button",
            class: "chip",
            "aria-pressed": String(current === key),
            "data-category": key,
            onClick: () => onChoose(key),
          },
          key === "all" ? t("ui.picker.all") : t(`categories.${key}`),
        ),
      ),
    ),
  );
}
