// The minutes: the result first. Beside it, the person votes, decides and approves.
import { api } from "../../api.js";
import { errorBox, mapLink } from "../../components.js";
import { h } from "../../dom.js";
import { setCurrentProject } from "../../app.js";
import { createScreen } from "../../screen.js";
import { t } from "../../texts.js";
import { minutesDocument } from "./document.js";
import { reviewActions } from "../review-actions.js";
import { questionsCard } from "./questions.js";
import { decisionCard, yourVoteCard } from "./your-say.js";

export function showMinutes(main, reviewId) {
  const screen = createScreen(main);
  const base = `/api/reviews/${reviewId}`;
  const state = {
    view: null,
    minutes: null,
    error: null,
    actionError: null,
    // What the person is typing, kept apart so redraws never lose it:
    draft: null, // The corrected Markdown, while correcting.
    decision: { value: null, reason: null }, // Until saved.
    voteReasons: {}, // agenda item id -> reason for the person's vote.
    justApproved: false, // The stamp comes down once, right after approving.
    questions: null, // Ruegos y preguntas, once loaded.
    asking: { target: "secretary", text: "" },
    questionError: null,
  };
  let closed = false;
  let pollTimer = null;

  // What the pieces of the screen may read and do.
  const ctx = {
    state,
    redraw: render,
    act,
    async vote(itemId, value) {
      await attempt(async () => {
        state.view = await api.post(`${base}/vote`, {
          agenda_item_id: itemId,
          vote: value,
          reason: state.voteReasons[itemId] ?? "",
        });
        state.minutes = await api.get(`${base}/minutes`); // The minutes show the vote too.
      });
    },
    async ask() {
      state.questionError = null;
      try {
        state.questions = await api.post(`${base}/questions`, state.asking);
        state.asking.text = "";
        poll();
      } catch (error) {
        state.questionError = error;
      }
      render();
    },
    async approve() {
      if (!confirm(t("ui.minutes.approve_confirm"))) return;
      const { value, reason } = state.decision;
      // Stop at the first failure: reloading would clear its error from the screen.
      if (!(await act("post", "decision", { decision: value, reason }))) return;
      if (!(await act("post", "approve"))) return;
      state.justApproved = true;
      await attempt(async () => {
        state.view = await api.get(base);
      });
      state.justApproved = false; // Later redraws leave the stamp where it fell.
    },
  };

  load();
  return () => {
    closed = true;
    clearTimeout(pollTimer);
    screen.close();
  };

  async function loadQuestions() {
    try {
      state.questions = await api.get(`${base}/questions`);
    } catch {
      state.questions = state.questions ?? []; // never stops the minutes
    }
  }

  /** While an answer is on its way, ask again every two seconds. */
  function poll() {
    clearTimeout(pollTimer);
    if (closed || !state.questions?.some((q) => q.status === "pending")) return;
    pollTimer = setTimeout(async () => {
      await loadQuestions();
      if (closed) return;
      render();
      poll();
    }, 2000);
  }

  async function load() {
    try {
      state.view = await api.get(base);
      setCurrentProject(state.view.project_id);
      state.minutes = await api.get(`${base}/minutes`);
      state.error = null;
      await loadQuestions();
      poll();
    } catch (error) {
      state.error = error;
    }
    render();
  }

  /** An action that returns the minutes (edit, decide, approve). True if it worked. */
  function act(method, path, body) {
    return attempt(async () => {
      state.minutes = await api[method](`${base}/${path}`, body);
    });
  }

  async function attempt(action) {
    state.actionError = null;
    try {
      await action();
    } catch (error) {
      state.actionError = error;
    }
    render();
    return !state.actionError;
  }

  function render() {
    const { minutes } = state;
    if (!minutes) {
      // 404: the secretary has not finished yet.
      if (state.error?.status === 404) screen.draw(notReady(reviewId));
      else screen.drawWaiting(state.error, load);
      return;
    }
    const approved = minutes.status === "approved";
    screen.draw(
      header(reviewId, minutes, state, state.view ? reviewActions(state, render) : null),
      state.actionError ? errorBox(state.actionError) : null,
      h(
        "div",
        { class: "columns" },
        h("div", { class: "minutes-main" }, minutesDocument(ctx, approved), questionsCard(ctx)),
        h("aside", { class: "side" }, yourVoteCard(ctx, approved), decisionCard(ctx, approved)),
      ),
    );
  }
}

/** "Acta", or "Acta n.º 3" once approved, with its stamp: Borrador or Aprobada. */
function header(reviewId, minutes, state, actions) {
  const approved = minutes.status === "approved";
  const { view } = state;
  const link = (href, label, download = false) => h("a", { href, class: "button secondary", download }, label);
  return h(
    "header",
    { class: "page-header" },
    h(
      "div",
      { class: "badges" },
      h("span", { class: "strong" }, approved ? t("ui.minutes.numbered", { number: minutes.number }) : t("ui.minutes.title")),
      h(
        "span",
        { class: `stamp ${approved ? "approved" : "draft"}${state.justApproved ? " falling" : ""}` },
        approved ? t("minutes.status_approved") : t("minutes.status_draft"),
      ),
    ),
    h(
      "div",
      { class: "actions" },
      actions,
      link(`#/revision/${reviewId}`, t("ui.minutes.back_to_room")),
      view ? mapLink(view) : null,
      link(`/api/reviews/${reviewId}/minutes.md`, t("ui.minutes.download"), true),
      link(`/api/reviews/${reviewId}/log.jsonl`, t("ui.minutes.download_log"), true),
    ),
  );
}

function notReady(reviewId) {
  return h(
    "div",
    { class: "notice" },
    h("span", {}, t("ui.minutes.not_ready")),
    h("a", { href: `#/revision/${reviewId}` }, t("ui.minutes.back_to_room")),
  );
}
