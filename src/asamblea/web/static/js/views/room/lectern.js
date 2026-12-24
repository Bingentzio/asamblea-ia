// The middle of the hall. What it shows depends on the moment:
// - a speaker preparing a statement, or the one who just spoke, saying it little by little;
// - the person, when the assembly waits for them between rounds;
// - the result of each agenda item, once the speakers have voted and the session is over.
// The secretary writing is shown at the table, not here (see hall.js).
import { avatar, speakerOf, stanceBadge, isExploring } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const LECTERN_SIZE = 96;
const VOTE_ORDER = ["for", "against", "abstain"];

/**
 * What happens in the hall now:
 * - `speaker` at the lectern: the last one who spoke, with their `statement`, stays there
 *   while the next one prepares. Before anyone has spoken, the one preparing goes up.
 * - `next`: the id of the speaker preparing their turn in their seat.
 * - `secretary`: the secretary is writing (shown at the table).
 * - `you`: the assembly waits for the person.
 * Once the review has stopped, everyone sits down.
 */
export function whoIsAtTheLectern(view, current) {
  if (view.status === "awaiting_person") return { you: true };
  if (!view.is_running) return null;
  const preparing = current?.profile_id ?? null;
  const last = view.statements.at(-1);
  if (last) {
    return {
      speaker: speakerOf(view, last.profile_id),
      statement: last,
      next: preparing !== last.profile_id ? preparing : null,
      secretary: Boolean(current && !current.profile_id),
    };
  }
  if (preparing) return { speaker: speakerOf(view, preparing), preparing: true };
  return { secretary: Boolean(current) };
}

/** The card in the middle of the hall, or null when there is nothing to show. */
export function lecternCard(view, lectern) {
  if (lectern?.you) return card("your-turn", yourTurn(view));
  if (lectern?.preparing) return card("", preparing(lectern.speaker));
  if (lectern?.statement) return card("", speaking(view, lectern));
  if (!view.statements.length) return card("", h("p", { class: "muted" }, t("ui.room.nobody_yet")));
  const voted = view.votes.some((v) => v.voter_kind === "speaker");
  return voted && !view.is_running ? card("results", results(view)) : null;
}

const card = (kind, content) => h("div", { class: `lectern ${kind}`.trim() }, content);

function preparing(speaker) {
  return h(
    "div",
    { class: "lectern-speaker" },
    avatar(speaker, { size: LECTERN_SIZE }),
    h("p", { class: "pulse" }, t("ui.room.preparing", { name: speaker.name })),
  );
}

function yourTurn(view) {
  // After the deep reading nobody has met yet: the person decides whether they do.
  const hint = view.phase === "read" ? "ui.room.your_turn_reading" : "ui.room.your_turn_hint";
  return h(
    "div",
    { class: "lectern-speaker" },
    h("span", { class: "avatar you", style: `--size:${LECTERN_SIZE}px` }, t("ui.room.you")),
    h("div", {}, h("strong", {}, t("ui.room.your_turn")), h("p", {}, t(hint))),
  );
}

/** The result of each item, as the speakers voted. Advisory: the person decides. */
function results(view) {
  return h(
    "div",
    { class: "results" },
    h("strong", {}, t(isExploring(view) ? "minutes.preferences" : "ui.room.results")),
    h(
      "ul",
      {},
      view.items.map((item) => {
        const counts = {};
        for (const v of view.votes) {
          if (v.voter_kind === "speaker" && v.agenda_item_id === item.id) counts[v.vote] = (counts[v.vote] ?? 0) + 1;
        }
        const tally = isExploring(view)
          ? ""
          : VOTE_ORDER.filter((key) => counts[key])
              .map((key) => t(`ui.minutes.count_${key}_${counts[key] === 1 ? "one" : "many"}`, { n: counts[key] }))
              .join(", ");
        return h(
          "li",
          {},
          h("span", { class: "result-title" }, t("minutes.item_heading", { position: item.position, title: item.title })),
          h("span", { class: "small muted" }, tally),
          item.outcome ? h("span", { class: `badge outcome-${item.outcome}` }, t(`outcomes.${item.outcome}`)) : null,
        );
      }),
    ),
    h("p", { class: "small muted" }, t("ui.room.results_note")),
  );
}

/** The one who just spoke. A new statement is said little by little; the face shows the stance at the end. */
function speaking(view, { speaker, statement }) {
  const stance = statement.stances[0];
  const target = stance?.target ? speakerOf(view, stance.target).name : null;
  // The room redraws often (the next call starts at once): the statement goes on
  // from where it was, it does not start again nor jump to the end.
  if (stance && !startedAt.has(statement.id)) startedAt.set(statement.id, performance.now());
  const start = startedAt.get(statement.id);
  const animate = stance && !reducedMotion() && performance.now() - start < sayingTime(stance.reason);
  const face = avatar(speaker, { size: LECTERN_SIZE, mood: animate ? null : stance?.stance });
  // Not announced as it is typed, letter by letter: the statement is read in the list below.
  const words = stance ? h("p", {}, animate ? "" : stance.reason) : null;
  const badge = stance ? stanceBadge(stance.stance, target) : null;
  if (animate) {
    face.classList.add("arriving");
    badge.classList.add("waiting");
    sayLittleByLittle(words, stance.reason, start, () => {
      const withStance = avatar(speaker, { size: LECTERN_SIZE, mood: stance.stance });
      withStance.classList.add("arriving");
      face.replaceWith(withStance);
      badge.classList.remove("waiting");
    });
  }
  return h("div", { class: "lectern-speaker" }, face, h("div", {}, h("strong", {}, speaker.name), words, badge));
}

// When each statement started to be said at the lectern.
const startedAt = new Map();
const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const sayingTime = (text) => Math.min(2600, 18 * text.length);

/** Writes `text` into `element` a few characters at a time from `start`, then calls `done`. */
function sayLittleByLittle(element, text, start, done) {
  const duration = sayingTime(text);
  const drawnAt = performance.now();
  const step = (now) => {
    if (!element.isConnected && now - drawnAt > 50) return; // The room was drawn again: it goes on there.
    const shown = Math.ceil((text.length * (now - start)) / duration);
    element.textContent = text.slice(0, shown);
    if (shown < text.length) requestAnimationFrame(step);
    else done();
  };
  requestAnimationFrame(step);
}
