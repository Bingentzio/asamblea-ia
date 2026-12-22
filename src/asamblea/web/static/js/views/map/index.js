// The debate map: who supports, qualifies or rebuts whom.
//
// The drawing is in graph.js and the links in links.js; this screen loads the
// review, keeps the filters and the selection, and shows beside the drawing what
// was said on the arrow or face the person chose. While the debate goes on, the
// map grows with each statement.
import { api } from "../../api.js";
import { errorBox, person, speakerOf, stanceBadge } from "../../components.js";
import { h } from "../../dom.js";
import { icon } from "../../icons.js";
import { setCurrentProject } from "../../main.js";
import { createScreen } from "../../screen.js";
import { t } from "../../texts.js";
import { stanceBlock } from "../room/statements.js";
import { debateGraph, fit, initialLayout, zoom } from "./graph.js";
import { PROPOSAL, debateLinks, debateRounds } from "./links.js";

const STANCES = ["support", "qualify", "rebut"];
const FINISHED = ["minutes_draft", "approved"];
// The events after which a running debate has something new to draw.
const RELOAD_ON = ["statement_added", "round_finished", "minutes_ready", "stopped"];

export function showMap(main, reviewId) {
  const screen = createScreen(main);
  const state = {
    view: null,
    error: null,
    filters: { item: null, round: null }, // null: every item, every round.
    selected: null, // { kind: "link" | "node", key }.
    layout: null, // Where each face is and what part of the map is in sight.
  };

  const events = new EventSource(`/api/reviews/${reviewId}/events`);
  let reloadTimer = null;
  for (const type of RELOAD_ON) {
    events.addEventListener(type, () => {
      clearTimeout(reloadTimer);
      reloadTimer = setTimeout(load, 150);
    });
  }

  load();
  return () => {
    screen.close();
    events.close();
    clearTimeout(reloadTimer);
  };

  async function load() {
    try {
      state.view = await api.get(`/api/reviews/${reviewId}`);
      setCurrentProject(state.view.project_id);
      state.layout ??= initialLayout(state.view.speakers, { narrow: matchMedia("(max-width: 700px)").matches });
      state.error = null;
    } catch (error) {
      state.error = error;
    }
    render();
  }

  function select(selection) {
    state.selected = selection;
    render();
    // On a phone what was said is below the map: bring it into sight.
    if (selection && matchMedia("(max-width: 960px)").matches) {
      main.querySelector(".map-details")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function render() {
    const { view } = state;
    if (!view) {
      screen.drawWaiting(state.error, load);
      return;
    }
    const links = debateLinks(view, state.filters);
    // A selection the filters hid is let go.
    if (state.selected?.kind === "link" && !links.some((l) => l.key === state.selected.key)) state.selected = null;
    screen.draw(
      header(view),
      state.error ? errorBox(state.error, load) : null,
      filters(view, state, render),
      h(
        "div",
        { class: "columns map-columns" },
        h(
          "section",
          { class: "card map-card" },
          links.length
            ? debateGraph({ view, links, layout: state.layout, selected: state.selected, onSelect: select })
            : h("p", { class: "muted map-empty" }, t("ui.map.empty")),
          zoomButtons(state, render),
        ),
        h("aside", { class: "side map-side" }, details(view, links, state.selected, select), legend(), summary(links)),
      ),
    );
  }
}

function header(view) {
  const link = (href, label, cls = "button secondary") => h("a", { href, class: cls }, label);
  return h(
    "header",
    { class: "page-header" },
    h("div", {}, h("div", { class: "muted small" }, t("ui.map.title")), h("h1", {}, view.question)),
    h(
      "div",
      { class: "header-actions" },
      link(`#/revision/${view.id}`, t("ui.map.back_to_room")),
      FINISHED.includes(view.status) ? link(`#/revision/${view.id}/acta`, t("ui.room.see_minutes")) : null,
    ),
  );
}

/** Which agenda item and which round: chips, "all" first. */
function filters(view, state, render) {
  const chips = (label, options, current, choose) =>
    h(
      "div",
      { class: "map-filter" },
      h("span", { class: "label small" }, label),
      h(
        "div",
        { class: "chips" },
        options.map(([value, text]) =>
          h(
            "button",
            {
              type: "button",
              class: "chip",
              "aria-pressed": String(current === value),
              onClick: () => {
                choose(value);
                render();
              },
            },
            text,
          ),
        ),
      ),
    );
  const rounds = debateRounds(view);
  return h(
    "div",
    { class: "map-filters" },
    view.items.length > 1
      ? chips(
          t("ui.map.item"),
          [[null, t("ui.map.all_items")], ...view.items.map((i) => [i.id, t("ui.room.item_number", { n: i.position })])],
          state.filters.item,
          (value) => {
            state.filters.item = value;
          },
        )
      : null,
    rounds.length > 1
      ? chips(
          t("ui.map.round"),
          [[null, t("ui.map.all_rounds")], ...rounds.map((r) => [r, t("ui.room.round", { n: r })])],
          state.filters.round,
          (value) => {
            state.filters.round = value;
          },
        )
      : null,
  );
}

function zoomButtons(state, render) {
  const button = (label, action) =>
    h(
      "button",
      {
        type: "button",
        class: "secondary",
        onClick: () => {
          action(state.layout);
          render();
        },
      },
      label,
    );
  return h(
    "div",
    { class: "map-zoom" },
    button(t("ui.map.zoom_in"), (layout) => zoom(layout, 1 / 1.25)),
    button(t("ui.map.zoom_out"), (layout) => zoom(layout, 1.25)),
    button(t("ui.map.fit"), fit),
    h("span", { class: "small muted" }, t("ui.map.how_to_move")),
  );
}

// --- beside the drawing -----------------------------------------------------------------------

/** What was said on the chosen arrow, or everything a chosen face said and heard. */
function details(view, links, selected, select) {
  if (!selected) {
    return h("section", { class: "side-block" }, h("h2", {}, t("ui.map.pick_title")), h("p", { class: "muted" }, t("ui.map.pick_hint")));
  }
  if (selected.kind === "link") {
    const link = links.find((l) => l.key === selected.key);
    return h(
      "section",
      { class: "side-block map-details" },
      h("h2", {}, t("ui.map.selected_link")),
      h("p", { class: "strong" }, `${nameOf(view, link.from)} → ${nameOf(view, link.to)}`),
      h("div", { class: "badges" }, stanceBadge(link.stance)),
      link.said.map(({ statement, stance }) =>
        h(
          "div",
          { class: "map-said" },
          h("div", { class: "small muted" }, t("ui.room.round", { n: statement.round })),
          stanceBlock(view, statement, stance),
        ),
      ),
    );
  }
  const id = selected.key;
  const given = links.filter((l) => l.from === id);
  const received = links.filter((l) => l.to === id);
  const row = (link, other) =>
    h(
      "li",
      {},
      h(
        "button",
        { type: "button", class: "link map-row", onClick: () => select({ kind: "link", key: link.key }) },
        icon(link.stance, 15),
        t("ui.map.row", { stance: t(`stances.${link.stance}`), name: nameOf(view, other), n: link.said.length }),
      ),
    );
  return h(
    "section",
    { class: "side-block map-details" },
    id === PROPOSAL ? h("h2", {}, t("ui.map.proposal")) : person(speakerOf(view, id), { size: 56 }),
    id === PROPOSAL
      ? null
      : [
          h("h3", {}, t("ui.map.says")),
          given.length ? h("ul", { class: "map-rows" }, given.map((l) => row(l, l.to))) : h("p", { class: "muted small" }, t("ui.map.nothing")),
        ],
    h("h3", {}, t("ui.map.hears")),
    received.length ? h("ul", { class: "map-rows" }, received.map((l) => row(l, l.from))) : h("p", { class: "muted small" }, t("ui.map.nothing")),
  );
}

/** How to read the arrows: colour, icon, text and the line's pattern, as in the sketch. */
function legend() {
  return h(
    "section",
    { class: "side-block" },
    h("h2", {}, t("ui.map.legend")),
    h(
      "ul",
      { class: "map-legend" },
      STANCES.map((stance) =>
        h(
          "li",
          { class: `stance-${stance}` },
          h("span", { class: `map-sample ${stance}`, "aria-hidden": "true" }),
          icon(stance, 15),
          h("span", {}, t(`ui.map.legend_${stance}`)),
        ),
      ),
    ),
    h("p", { class: "small muted" }, t("ui.map.legend_more")),
  );
}

/** How many answers of each kind, and the reminder that agents agreeing is not being right. */
function summary(links) {
  const count = (stance) => links.filter((l) => l.stance === stance).reduce((n, l) => n + l.said.length, 0);
  const toPeople = links.filter((l) => l.to !== PROPOSAL).reduce((n, l) => n + l.said.length, 0);
  const toProposal = links.filter((l) => l.to === PROPOSAL).reduce((n, l) => n + l.said.length, 0);
  return h(
    "section",
    { class: "side-block" },
    h("p", { class: "small" }, t("ui.map.summary", { people: toPeople, proposal: toProposal })),
    h(
      "div",
      { class: "badges" },
      STANCES.map((stance) => h("span", { class: `badge stance-${stance}` }, icon(stance, 14), `${t(`stances.${stance}`)} · ${count(stance)}`)),
    ),
    h("p", { class: "small muted" }, t("ui.map.disclaimer")),
  );
}

const nameOf = (view, id) => (id === PROPOSAL ? t("ui.map.proposal") : speakerOf(view, id).name);
