// The hall: seats in a semicircle, the lectern in the middle and the chairing
// table at the front. Whoever speaks leaves an empty seat behind.
import { avatar, person, speakerOf, stanceBadge } from "../../components.js";
import { h } from "../../dom.js";
import { icon } from "../../icons.js";
import { t } from "../../texts.js";

const SEAT_SIZE = 64;
const LECTERN_SIZE = 96;

/** current: the call in progress ("call_started"), or null. */
export function hall(view, current) {
  const lectern = whoIsAtTheLectern(view, current);
  const seats = [...view.speakers, { id: "you", name: t("ui.room.you"), you: true }];
  return h(
    "section",
    { class: "hall", "aria-label": t("ui.room.hall_label") },
    h(
      "ul",
      { class: "seats" },
      seats.map((seat, index) => seatFor(view, seat, index, seats.length, lectern)),
    ),
    // Once the session is over nobody is at the lectern, and it is not drawn.
    lectern?.speaker ? h("div", { class: "podium", "aria-hidden": "true" }) : null,
    lectern || !view.statements.length ? h("div", { class: "lectern" }, lecternContent(view, lectern)) : null,
    h(
      "div",
      { class: "table" },
      h("span", {}, h("strong", {}, t("ui.room.moderator")), h("small", {}, t("ui.room.gives_floor"))),
      h("span", {}, h("strong", {}, t("ui.room.secretary")), h("small", {}, t("ui.room.takes_minutes"))),
    ),
  );
}

/**
 * - A speaker preparing a statement (a call in progress), or the secretary writing.
 * - Between turns, the last one who spoke.
 * - Nobody once the review has stopped: everyone sits down.
 */
function whoIsAtTheLectern(view, current) {
  if (current?.profile_id) return { speaker: speakerOf(view, current.profile_id), preparing: true };
  if (current) return { secretary: true };
  if (!view.is_running) return null;
  const last = view.statements.at(-1);
  return last ? { speaker: speakerOf(view, last.profile_id), statement: last } : null;
}

function seatFor(view, seat, index, count, lectern) {
  // From left to right along a semicircle; positions in % of the hall.
  const angle = Math.PI - (Math.PI * (index + 0.5)) / count;
  const position = `--x:${50 + 44 * Math.cos(angle)}%;--y:${74 - 58 * Math.sin(angle)}%`;

  if (seat.you) {
    return h(
      "li",
      { class: "seat you", style: position },
      h("span", { class: "avatar you", style: `--size:${SEAT_SIZE}px` }, t("ui.room.you")),
      h("span", { class: "seat-name" }, t("ui.room.your_seat")),
    );
  }
  const away = lectern?.speaker?.id === seat.id;
  const mood = lastStanceOf(view, seat.id);
  if (away) {
    return h(
      "li",
      { class: "seat empty", style: position },
      h("span", { class: "avatar ghost", style: `--size:${SEAT_SIZE}px`, "aria-hidden": "true" }),
      h("span", { class: "seat-name" }, `${seat.name}, ${t("ui.room.at_lectern")}`),
    );
  }
  const moodBadge = mood ? h("span", { class: `seat-mood stance-${mood}` }, icon(mood, 13), t(`stances.${mood}`)) : null;
  return h("li", { class: "seat", style: position }, person(seat, { size: SEAT_SIZE, mood, extra: moodBadge }));
}

/** Supports, qualifies or rebuts, in the speaker's last statement (first agenda item). */
function lastStanceOf(view, profileId) {
  const said = view.statements.filter((s) => s.profile_id === profileId);
  return said.at(-1)?.stances[0]?.stance ?? null;
}

function lecternContent(view, lectern) {
  if (!lectern) return h("p", { class: "muted" }, t("ui.room.nobody_yet"));
  if (lectern.secretary) return h("p", { class: "pulse" }, t("ui.room.secretary_writing"));

  const { speaker, statement, preparing } = lectern;
  if (preparing) {
    return h(
      "div",
      { class: "lectern-speaker" },
      avatar(speaker, { size: LECTERN_SIZE }),
      h("p", { class: "pulse" }, t("ui.room.preparing", { name: speaker.name })),
    );
  }
  const stance = statement.stances[0];
  const target = stance?.target ? speakerOf(view, stance.target).name : null;
  // A new statement is said little by little; the face shows the stance at the end.
  const speaking = stance && !alreadySaid.has(statement.id) && !reducedMotion();
  alreadySaid.add(statement.id);
  const face = avatar(speaker, { size: LECTERN_SIZE, mood: speaking ? null : stance?.stance });
  if (speaking) face.classList.add("arriving");
  const words = stance ? h("p", { "aria-live": "polite" }, speaking ? "" : stance.reason) : null;
  const badge = stance ? stanceBadge(stance.stance, target) : null;
  if (speaking) {
    badge.classList.add("waiting");
    sayLittleByLittle(words, stance.reason, () => {
      const withStance = avatar(speaker, { size: LECTERN_SIZE, mood: stance.stance });
      withStance.classList.add("arriving");
      face.replaceWith(withStance);
      badge.classList.remove("waiting");
    });
  }
  return h(
    "div",
    { class: "lectern-speaker" },
    face,
    h("div", {}, h("strong", {}, speaker.name), words, badge),
  );
}

// Statements already said at the lectern: a redraw shows them whole, without starting over.
const alreadySaid = new Set();
const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Writes `text` into `element` a few characters at a time, then calls `done`. */
function sayLittleByLittle(element, text, done) {
  const duration = Math.min(2600, 18 * text.length);
  const start = performance.now();
  const step = (now) => {
    if (!element.isConnected && now - start > 50) return; // The room was drawn again.
    const shown = Math.ceil((text.length * (now - start)) / duration);
    element.textContent = text.slice(0, shown);
    if (shown < text.length) requestAnimationFrame(step);
    else done();
  };
  requestAnimationFrame(step);
}
