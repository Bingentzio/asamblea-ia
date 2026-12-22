// The minutes: the result first, then the person votes, decides and approves.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h, mount } from "../dom.js";
import { icon } from "../icons.js";
import { setCurrentProject } from "../main.js";
import { renderMarkdown } from "../markdown.js";
import { t } from "../texts.js";

const VOTES = ["for", "against", "abstain"];
const DECISIONS = ["accepted", "pending", "rejected"];
const VOTE_ICON = { for: "support", against: "rebut", abstain: "qualify" };

export function showMinutes(main, reviewId) {
  // `draft` holds the text being corrected, so other actions on the screen never lose it.
  const state = { view: null, minutes: null, error: null, actionError: null, draft: null };
  const decision = { value: null, reason: null };
  const reasons = {}; // Reason typed for the person's vote on each item.

  let alive = true; // False once the person leaves: late answers must not draw this screen.
  load();
  return () => {
    alive = false;
  };

  async function load() {
    try {
      state.view = await api.get(`/api/reviews/${reviewId}`);
      setCurrentProject(state.view.project_id);
      state.minutes = await api.get(`/api/reviews/${reviewId}/minutes`);
      state.error = null;
    } catch (error) {
      state.error = error;
    }
    render();
  }

  async function act(method, path, body) {
    state.actionError = null;
    try {
      state.minutes = await api[method](`/api/reviews/${reviewId}/${path}`, body);
    } catch (error) {
      state.actionError = error;
    }
    render();
  }

  async function vote(itemId, value) {
    state.actionError = null;
    try {
      state.view = await api.post(`/api/reviews/${reviewId}/vote`, {
        agenda_item_id: itemId,
        vote: value,
        reason: reasons[itemId] ?? "",
      });
      state.minutes = await api.get(`/api/reviews/${reviewId}/minutes`);
    } catch (error) {
      state.actionError = error;
    }
    render();
  }

  function personVotes(approved) {
    const { view } = state;
    return h(
      "section",
      { class: "card side-card" },
      h("h2", {}, t("ui.minutes.your_vote")),
      h("p", { class: "small muted" }, t("ui.minutes.your_vote_hint")),
      view.items.map((item) => {
        const mine = view.votes.find((v) => v.voter_kind === "person" && v.agenda_item_id === item.id);
        if (reasons[item.id] === undefined) reasons[item.id] = mine?.reason ?? "";
        return h(
          "div",
          { class: "vote-item" },
          h("div", { class: "strong" }, `${item.position}. ${item.title}`),
          h(
            "div",
            { class: "chips", role: "group", "aria-label": `${t("ui.minutes.your_vote")} ${item.position}` },
            VOTES.map((value) =>
              h(
                "button",
                {
                  type: "button",
                  class: `chip vote-${value}`,
                  disabled: approved,
                  "aria-pressed": String(mine?.vote === value),
                  onClick: () => vote(item.id, value),
                },
                icon(VOTE_ICON[value], 15),
                t(`votes.${value}`),
              ),
            ),
          ),
          h("input", {
            type: "text",
            value: reasons[item.id],
            disabled: approved,
            placeholder: t("ui.minutes.reason"),
            "aria-label": t("ui.minutes.reason"),
            onInput: (event) => {
              reasons[item.id] = event.target.value;
            },
          }),
        );
      }),
    );
  }

  function decisionBlock(approved) {
    const { minutes } = state;
    if (decision.value === null) decision.value = minutes.decision;
    if (decision.reason === null) decision.reason = minutes.decision_reason;
    return h(
      "section",
      { class: "card side-card" },
      h("h2", {}, t("ui.minutes.decision")),
      h(
        "div",
        { class: "chips", role: "group", "aria-label": t("ui.minutes.decision") },
        DECISIONS.map((value) =>
          h(
            "button",
            {
              type: "button",
              class: `chip decision-${value}`,
              disabled: approved,
              "aria-pressed": String(decision.value === value),
              onClick: () => {
                decision.value = value;
                render();
              },
            },
            t(`decisions.${value}`),
          ),
        ),
      ),
      h(
        "label",
        { class: "field" },
        h("span", {}, t("ui.minutes.reason")),
        h("textarea", {
          rows: 3,
          value: decision.reason,
          disabled: approved,
          onInput: (event) => {
            decision.reason = event.target.value;
          },
        }),
      ),
      approved
        ? h("p", { class: "notice success" }, icon("check", 16), t("ui.minutes.approved"))
        : h(
            "div",
            { class: "actions column" },
            h(
              "button",
              {
                type: "button",
                class: "secondary",
                onClick: () => act("post", "decision", { decision: decision.value, reason: decision.reason }),
              },
              t("ui.minutes.save_decision"),
            ),
            h(
              "button",
              {
                type: "button",
                class: "primary big",
                onClick: async () => {
                  if (!confirm(t("ui.minutes.approve_confirm"))) return;
                  await act("post", "decision", { decision: decision.value, reason: decision.reason });
                  if (!state.actionError) await act("post", "approve");
                  state.view = await api.get(`/api/reviews/${reviewId}`);
                  render();
                },
              },
              t("ui.minutes.approve"),
            ),
            h("small", { class: "muted" }, t("ui.minutes.approve_hint")),
          ),
    );
  }

  function document_(approved) {
    const { minutes } = state;
    if (state.draft !== null) {
      const area = h("textarea", {
        rows: 30,
        class: "mono",
        value: state.draft,
        onInput: (event) => {
          state.draft = event.target.value;
        },
      });
      return h(
        "article",
        { class: "card minutes-doc" },
        area,
        h(
          "div",
          { class: "actions" },
          h(
            "button",
            {
              type: "button",
              class: "secondary",
              onClick: () => {
                state.draft = null;
                render();
              },
            },
            t("ui.common.cancel"),
          ),
          h(
            "button",
            {
              type: "button",
              class: "primary",
              onClick: async () => {
                await act("put", "minutes", { markdown: state.draft });
                if (!state.actionError) state.draft = null;
                render();
              },
            },
            t("ui.common.save"),
          ),
        ),
      );
    }
    return h(
      "article",
      { class: "card minutes-doc" },
      minutes.is_edited ? h("p", { class: "small muted" }, t("ui.minutes.edited_note")) : null,
      renderMarkdown(minutes.markdown),
      approved
        ? null
        : h(
            "button",
            {
              type: "button",
              class: "link",
              onClick: () => {
                state.draft = minutes.markdown;
                render();
              },
            },
            t("ui.minutes.edit"),
          ),
    );
  }

  function render() {
    if (!alive) return;
    if (!state.minutes) {
      const notReady = state.error?.status === 404;
      mount(
        main,
        notReady
          ? h(
              "div",
              { class: "notice" },
              h("span", {}, t("ui.minutes.not_ready")),
              h("a", { href: `#/revision/${reviewId}` }, t("ui.minutes.back_to_room")),
            )
          : state.error
            ? errorBox(state.error, load)
            : h("p", { class: "muted" }, t("ui.common.loading")),
      );
      return;
    }
    const approved = state.minutes.status === "approved";
    mount(
      main,
      h(
        "header",
        { class: "page-header" },
        h(
          "div",
          {},
          h(
            "div",
            { class: "badges" },
            h("span", { class: "strong" }, t("ui.minutes.title")),
            h("span", { class: `badge ${approved ? "outcome-agreement" : "draft"}` },
              approved ? t("minutes.status_approved") : t("minutes.status_draft")),
          ),
        ),
        h(
          "div",
          { class: "actions" },
          h("a", { href: `#/revision/${reviewId}`, class: "button secondary" }, t("ui.minutes.back_to_room")),
          h("a", { href: `/api/reviews/${reviewId}/minutes.md`, class: "button secondary", download: true },
            t("ui.minutes.download")),
          h("a", { href: `/api/reviews/${reviewId}/log.jsonl`, class: "button secondary", download: true },
            t("ui.minutes.download_log")),
        ),
      ),
      state.actionError ? errorBox(state.actionError) : null,
      h(
        "div",
        { class: "columns" },
        document_(approved),
        h("aside", { class: "side" }, personVotes(approved), decisionBlock(approved)),
      ),
    );
  }
}
