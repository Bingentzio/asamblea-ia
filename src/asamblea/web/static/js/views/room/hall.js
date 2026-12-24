// The hall: seats in a semicircle, the lectern in the middle and the chairing
// table at the front. Whoever speaks leaves an empty seat behind; an arrow goes
// from the lectern to the one they answer. Speakers raise their hand to vote.
import { person, isExploring } from "../../components.js";
import { h, svg } from "../../dom.js";
import { icon } from "../../icons.js";
import { t } from "../../texts.js";
import { lecternCard, whoIsAtTheLectern } from "./lectern.js";

const SEAT_SIZE = 64;
const LECTERN_AT = { x: 50, y: 52 }; // In % of the hall, as the seats.
const VOTE_ICON = { for: "support", against: "rebut", abstain: "qualify" };

/** current: the call in progress ("call_started"), or null. */
export function hall(view, current) {
  const lectern = whoIsAtTheLectern(view, current);
  const seats = [...view.speakers, { id: "you", you: true }];
  const places = seats.map((_, index) => seatPlace(index, seats.length));
  const answered = answeredBy(view, lectern);
  return h(
    "section",
    { class: "hall", "aria-label": t("ui.room.hall_label") },
    answered ? arrow(places[seats.findIndex((s) => s.id === answered.id)], answered.stance) : null,
    h(
      "ul",
      { class: "seats" },
      seats.map((seat, index) => seatFor(view, seat, places[index], lectern, answered)),
    ),
    lectern?.speaker ? h("div", { class: "podium", "aria-hidden": "true" }) : null,
    lecternCard(view, lectern),
    chairingTable(lectern),
  );
}

/** From left to right along a semicircle. */
function seatPlace(index, count) {
  const angle = Math.PI - (Math.PI * (index + 0.5)) / count;
  return { x: 50 + 44 * Math.cos(angle), y: 74 - 58 * Math.sin(angle) };
}

/** The speaker that the one at the lectern supports, qualifies or rebuts, if any. */
function answeredBy(view, lectern) {
  const stance = lectern?.statement?.stances[0];
  if (!stance?.target || !view.speakers.some((s) => s.id === stance.target)) return null;
  return { id: stance.target, stance: stance.stance };
}

/** A line from the lectern to the seat answered, in the colour of the stance. */
function arrow(place, stance) {
  return svg(
    "svg",
    {
      class: `answer-arrow stance-${stance}`,
      viewBox: "0 0 100 100",
      preserveAspectRatio: "none",
      "aria-hidden": "true",
    },
    svg("line", {
      x1: LECTERN_AT.x,
      y1: LECTERN_AT.y,
      x2: place.x,
      y2: place.y,
      "vector-effect": "non-scaling-stroke",
    }),
  );
}

function seatFor(view, seat, place, lectern, answered) {
  const position = `--x:${place.x}%;--y:${place.y}%`;
  if (seat.you) {
    const turn = view.status === "awaiting_person";
    return h(
      "li",
      { class: `seat you${turn ? " turn" : ""}`, style: position },
      h("span", { class: "avatar you", style: `--size:${SEAT_SIZE}px` }, t("ui.room.you")),
      h("span", { class: "seat-name" }, turn ? t("ui.room.your_turn") : t("ui.room.your_seat")),
    );
  }
  if (lectern?.speaker?.id === seat.id) {
    return h(
      "li",
      { class: "seat empty", style: position },
      h("span", { class: "avatar ghost", style: `--size:${SEAT_SIZE}px`, "aria-hidden": "true" }),
      h("span", { class: "seat-name" }, `${seat.name}, ${t("ui.room.at_lectern")}`),
    );
  }
  const votes = view.votes.filter((v) => v.voter_kind === "speaker" && v.voter_id === seat.id);
  const mood = lastStanceOf(view, seat.id);
  const next = lectern?.next === seat.id;
  // Preparing their turn, that says most; once they have voted, the vote; else the last stance.
  const under = next
    ? h("span", { class: "seat-next pulse" }, t("ui.room.preparing_turn"))
    : votes.length
      ? votesOf(view, votes)
      : moodBadge(mood);
  const targeted = answered?.id === seat.id ? ` targeted stance-${answered.stance}` : "";
  return h(
    "li",
    { class: `seat${targeted}${next ? " next" : ""}`, style: position },
    votes.length ? raisedHand(votes) : null,
    person(seat, { size: SEAT_SIZE, mood, extra: under }),
  );
}

/** Supports, qualifies or rebuts, in the speaker's last statement (first agenda item). */
function lastStanceOf(view, profileId) {
  const said = view.statements.filter((s) => s.profile_id === profileId);
  return said.at(-1)?.stances[0]?.stance ?? null;
}

function moodBadge(mood) {
  if (!mood) return null;
  return h("span", { class: `seat-mood stance-${mood}` }, icon(mood, 13), t(`stances.${mood}`));
}

/** The hand up, in the colour of the vote (neutral if it differs between items). */
function raisedHand(votes) {
  const same = votes.every((v) => v.vote === votes[0].vote);
  const colour = same ? votes[0].vote : "mixed";
  return h("span", { class: `raised-hand vote-${colour}`, "aria-hidden": "true" }, icon("hand", 20));
}

/** The vote on each item: with one item, the vote; with several, numbered. */
function votesOf(view, votes) {
  const several = view.items.length > 1;
  return h(
    "span",
    { class: "seat-votes" },
    view.items.map((item) => {
      const vote = votes.find((v) => v.agenda_item_id === item.id);
      if (!vote) return null;
      const label = isExploring(view) ? t("ui.room.has_chosen") : t(`votes.${vote.vote}`);
      const title = several ? `${t("ui.room.item_number", { n: item.position })}: ${label}` : label;
      return h(
        "span",
        { class: `seat-vote vote-${vote.vote}`, title },
        icon(VOTE_ICON[vote.vote], 12),
        several ? `${item.position} ${label}` : label,
      );
    }),
  );
}

/** The moderator and the secretary. The secretary lights up while writing. */
function chairingTable(lectern) {
  const writing = Boolean(lectern?.secretary);
  return h(
    "div",
    { class: "table" },
    h("span", {}, h("strong", {}, t("ui.room.moderator")), h("small", {}, t("ui.room.gives_floor"))),
    h(
      "span",
      { class: writing ? "busy" : null, "aria-live": "polite" },
      h("strong", {}, t("ui.room.secretary")),
      h(
        "small",
        { class: writing ? "pulse" : null },
        writing ? t("ui.room.writing") : t("ui.room.takes_minutes"),
      ),
    ),
  );
}
