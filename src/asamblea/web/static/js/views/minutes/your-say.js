// The person's part, beside the minutes: their own vote (shown apart, never
// added to the speakers'), their decision with its reason, and approval.
import { h } from "../../dom.js";
import { icon } from "../../icons.js";
import { t } from "../../texts.js";
import { votedText } from "./summary.js";

const VOTES = ["for", "against", "abstain"];
const VOTE_ICON = { for: "support", against: "rebut", abstain: "qualify" };
const DECISIONS = ["accepted", "pending", "rejected"];

export function yourVoteCard(ctx, approved) {
  const { view } = ctx.state;
  // Exploring options there is no text to vote on: the person decides below.
  if (view.review_type === "explore_options") return null;
  return h(
    "section",
    { class: "card side-card" },
    h("h2", {}, t("ui.minutes.your_vote")),
    h("p", { class: "small muted" }, t("ui.minutes.your_vote_hint")),
    view.items.map((item) => voteOnItem(ctx, item, approved)),
  );
}

function voteOnItem({ state, vote }, item, approved) {
  const mine = state.view.votes.find((v) => v.voter_kind === "person" && v.agenda_item_id === item.id);
  const inMinutes = state.minutes.payload.items.find((i) => i.id === item.id);
  state.voteReasons[item.id] ??= mine?.reason ?? "";
  // Approved minutes show what was saved, not what stayed typed in the field.
  if (approved) state.voteReasons[item.id] = mine?.reason ?? "";
  return h(
    "div",
    { class: "vote-item" },
    h("div", { class: "strong" }, `${item.position}. ${item.title}`),
    votedText(inMinutes),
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
      value: state.voteReasons[item.id],
      disabled: approved,
      placeholder: t("ui.minutes.reason"),
      "aria-label": t("ui.minutes.reason"),
      onInput: (event) => {
        state.voteReasons[item.id] = event.target.value;
      },
      // A reason written after voting is saved on leaving the field: it goes with the vote.
      onBlur: (event) => {
        if (!mine || state.voteReasons[item.id] === (mine.reason ?? "")) return;
        const save = () => vote(item.id, mine.vote);
        // Saving redraws the screen. If the field is left by pressing a button, a redraw
        // between pressing and releasing would lose that click: save as the click starts,
        // so both go one after the other.
        const pressed = event.relatedTarget?.closest?.("button");
        if (pressed) pressed.addEventListener("click", save, { once: true, capture: true });
        else save();
      },
    }),
  );
}

export function decisionCard({ state, redraw, act, approve }, approved) {
  const { decision, minutes } = state;
  decision.value ??= minutes.decision;
  decision.reason ??= minutes.decision_reason;

  const choice = (value) =>
    h(
      "button",
      {
        type: "button",
        class: `chip decision-${value}`,
        disabled: approved,
        "aria-pressed": String(decision.value === value),
        onClick: () => {
          decision.value = value;
          redraw();
        },
      },
      t(`decisions.${value}`),
    );
  const reason = h("textarea", {
    rows: 3,
    value: decision.reason,
    disabled: approved,
    onInput: (event) => {
      decision.reason = event.target.value;
    },
  });

  return h(
    "section",
    { class: "card side-card" },
    h("h2", {}, t("ui.minutes.decision")),
    h("div", { class: "chips", role: "group", "aria-label": t("ui.minutes.decision") }, DECISIONS.map(choice)),
    h("label", { class: "field" }, h("span", {}, t("ui.minutes.reason")), reason),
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
          // With a correction open, approving would fix the old text for good and lose it.
          h("button", { type: "button", class: "primary big", disabled: state.draft !== null, onClick: approve }, t("ui.minutes.approve")),
          h("small", { class: "muted" }, t(state.draft !== null ? "ui.minutes.approve_after_saving" : "ui.minutes.approve_hint")),
        ),
  );
}
