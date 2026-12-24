// The room: the live debate.
//
// The server sends an event each time something happens (someone takes the
// lectern, a statement is saved, a round ends...). The page then reloads the
// review and draws it again. Model text is always shown as plain text.
import { api } from "../../api.js";
import { errorBox, mapLink } from "../../components.js";
import { h } from "../../dom.js";
import { setCurrentProject } from "../../app.js";
import { actions, createScreen, followReview, latestOnly } from "../../screen.js";
import { t } from "../../texts.js";
import { reviewActions } from "../review-actions.js";
import { agendaAndProposal } from "./agenda.js";
import { findingsList } from "./findings.js";
import { hall } from "./hall.js";
import { minutesLink, personPanel } from "./person-panel.js";
import { phases } from "./phases.js";
import { readingPanel } from "./reading.js";
import { statementsList } from "./statements.js";

// Events after which the page reloads the review. "call_started" only moves
// someone to the lectern, so it is drawn without reloading.
const RELOAD_ON = [
  "connected",
  "statement_added",
  "proposal_ready",
  "reading_ready",
  "round_finished",
  "closed_early",
  "awaiting_person",
  "interrupted",
  "minutes_ready",
  "stopped",
];

export function showRoom(main, reviewId) {
  const screen = createScreen(main);
  const state = {
    view: null,
    project: null,
    current: null, // The call in progress, from "call_started": who is preparing to speak.
    error: null,
    offline: false, // The live stream was lost: what the room shows may be out of date.
    floor: { text: "", kind: "information" }, // What the person is typing between rounds.
    folds: new Map(), // Rounds of statements the person opened or closed.
    proposalWhole: false, // Long proposals are trimmed until the person asks to read them whole.
  };
  const run = actions(state, () => render());

  const stopFollowing = followReview(reviewId, RELOAD_ON, reload, {
    call_started: (call) => {
      state.current = call;
      render();
    },
    "after:stopped": () => {
      state.current = null;
    },
  }, (connected) => {
    state.offline = !connected;
    render();
  });
  const asking = latestOnly();

  reload();
  return () => {
    screen.close();
    stopFollowing();
  };

  async function reload() {
    const stillLatest = asking();
    try {
      const view = await api.get(`/api/reviews/${reviewId}`);
      if (!stillLatest()) return; // A newer answer is coming, or already here.
      state.view = view;
      if (state.project?.id !== state.view.project_id) {
        state.project = await api.get(`/api/projects/${state.view.project_id}`);
        setCurrentProject(state.project.id);
      }
      if (!state.view.is_running) state.current = null;
      state.error = null;
      // An action refused a moment ago says nothing about what the room shows now.
      if (!state.busy) state.actionError = null;
    } catch (error) {
      if (!stillLatest()) return;
      state.error = error;
    }
    render();
  }

  /** Something the person does (take the floor, continue...). True if it worked. */
  function act(path, body) {
    return run(async () => {
      const stillLatest = asking(); // What the action returns is newer than any reload on its way.
      const view = await api.post(`/api/reviews/${reviewId}/${path}`, body);
      if (stillLatest()) state.view = view;
    });
  }

  function render() {
    const { view, project } = state;
    if (!view) {
      screen.drawWaiting(state.error, reload);
      return;
    }
    screen.draw(
      h(
        "header",
        { class: "page-header" },
        h(
          "div",
          {},
          h("div", { class: "muted" }, t("ui.room.of_project", { name: project?.name ?? "" })),
          h("h1", {}, view.question),
        ),
        h(
          "div",
          { class: "header-actions" },
          view.connection_kind === "demo" ? h("span", { class: "badge demo" }, t("ui.common.demo_badge")) : null,
          reviewActions(state, render),
          mapLink(view),
          minutesLink(view),
        ),
      ),
      phases(view),
      view.closed_early && !["minutes_draft", "approved"].includes(view.status)
        ? h("p", { class: "notice" }, t(`ui.room.closed_early_${view.closed_early}`))
        : null,
      state.offline ? h("p", { class: "notice warning", role: "status" }, t("ui.room.offline")) : null,
      state.error && !state.offline ? errorBox(state.error, reload) : null,
      state.actionError ? errorBox(state.actionError) : null,
      personPanel(view, { act, floor: state.floor, redraw: render, busy: state.busy }),
      readingPanel(view),
      agendaAndProposal(view, state, render),
      hall(view, state.current),
      findingsList(view, state.folds),
      statementsList(view, state.folds),
    );
  }
}
