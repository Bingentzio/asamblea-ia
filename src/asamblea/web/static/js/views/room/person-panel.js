// What the person sees and can do, depending on the state of the review:
// - running: a "live" notice;
// - waiting for the person between rounds: take the floor, continue or adjourn;
// - stopped before the end: why, and resume or adjourn;
// - finished: a button to the minutes.
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const FINISHED = ["minutes_draft", "approved"];
// Not running, not finished and not waiting: it stopped (or the app closed under it).
const STOPPED = ["interrupted", "running", "convened"];

/**
 * act(path, body): sends the person's action and resolves to true if it worked.
 * floor: { text, kind }, what the person is typing; kept outside so redraws keep it.
 */
export function personPanel(view, { act, floor, redraw, busy }) {
  if (view.is_running) return liveNotice(view, act, busy);
  let panel = null;
  if (view.status === "awaiting_person" && view.phase === "read") panel = afterTheReading(view, act);
  else if (view.status === "awaiting_person") panel = takeTheFloor(view, { act, floor, redraw });
  else if (STOPPED.includes(view.status)) panel = stoppedNotice(view, act);
  // While one action is on its way, a second click would only be refused.
  if (busy) for (const button of panel?.querySelectorAll("button") ?? []) button.disabled = true;
  return panel;
}

function liveNotice(view, act, busy) {
  // Stopping waits for the call in progress: its answer is paid for and kept.
  const stop = view.is_stopping
    ? h("span", { class: "small muted" }, t("ui.room.stopping"))
    : h("button", { type: "button", class: "secondary small", disabled: busy, onClick: () => act("stop") }, t("ui.room.stop"));
  return h(
    "div",
    { class: "notice live" },
    h("span", { class: "dot", "aria-hidden": "true" }),
    h(
      "span",
      {},
      t("ui.room.live"),
      " · ",
      t("ui.room.calls", { made: view.calls_made, estimated: view.estimated_calls }),
      view.spending?.input_tokens
        ? [" · ", t("ui.room.tokens", {
            read: Math.round((view.spending.input_tokens - (view.spending.cache_read_tokens ?? 0)) / 1000),
          })]
        : null,
    ),
    stop,
  );
}

/** Once the minutes exist, the way to them goes in the header, beside the question. */
export function minutesLink(view) {
  if (!FINISHED.includes(view.status)) return null;
  return h("a", { href: `#/revision/${view.id}/acta`, class: "button primary big" }, t("ui.room.see_minutes"));
}

function stoppedNotice(view, act) {
  const byLimit = view.stop_reason === "call_limit";
  const title = view.status === "interrupted" ? t("ui.room.interrupted") : t("ui.room.not_running");
  const resume = byLimit
    ? button("primary", t("ui.room.remove_limit"), async () => {
        if (await act("call-limit", { max_calls: null })) act("run");
      })
    : button("primary", t("ui.room.resume"), () => act("run"));
  return h(
    "div",
    { class: "notice error", role: "alert" },
    h("div", {}, h("strong", {}, title), " ", stopReason(view.stop_reason)),
    h(
      "div",
      { class: "actions" },
      // Before the person takes the reading to the assembly there is no debate to adjourn.
      view.deep_reading && view.rounds_allowed === 0
        ? null
        : button("secondary", t("ui.room.adjourn"), () => {
            if (confirm(t("ui.room.adjourn_confirm"))) act("adjourn");
          }),
      resume,
    ),
  );
}

function stopReason(reason) {
  if (!reason) return null;
  if (reason === "call_limit") return t("ui.room.reason_call_limit");
  if (reason === "stopped_by_person") return t("ui.room.reason_stopped_by_person");
  if (reason === "server_stopped") return t("ui.room.reason_server_stopped");
  return t("ui.room.reason_error", { detail: reason });
}

function takeTheFloor(view, { act, floor, redraw }) {
  const roundDone = view.rounds_allowed;
  const text = h("textarea", {
    rows: 3,
    value: floor.text,
    "aria-label": t("ui.room.floor_label"),
    onInput: (event) => {
      floor.text = event.target.value;
    },
  });
  const kindChip = (kind) =>
    h(
      "button",
      {
        type: "button",
        class: "chip",
        "aria-pressed": String(floor.kind === kind),
        onClick: () => {
          floor.kind = kind;
          redraw();
        },
      },
      t(`ui.room.floor_${kind}`),
    );

  return h(
    "section",
    { class: "card person" },
    h("h2", {}, t("ui.room.awaiting_title", { n: roundDone })),
    yourNotes(view),
    h("label", { class: "field" }, h("span", {}, t("ui.room.floor_label")), text),
    h("div", { class: "chips", role: "group" }, kindChip("information"), kindChip("correction")),
    h(
      "div",
      { class: "actions" },
      button("secondary", t("ui.room.floor_send"), async () => {
        if (!floor.text.trim()) return;
        if (await act("floor", { text: floor.text.trim(), kind: floor.kind })) {
          floor.text = "";
          redraw();
        }
      }),
      button("secondary", t("ui.room.adjourn"), () => {
        if (confirm(t("ui.room.adjourn_confirm"))) act("adjourn");
      }),
      button("primary", t("ui.room.continue", { n: roundDone + 1 }), () => act("continue")),
    ),
  );
}

/** The deep reading is done: keep it as it is, or take it to the assembly. */
function afterTheReading(view, act) {
  const more = Math.max(0, view.estimated_calls - view.calls_made);
  return h(
    "section",
    { class: "card person" },
    h("h2", {}, t("ui.room.read_title")),
    h("p", {}, t("ui.room.read_hint")),
    h(
      "div",
      { class: "actions" },
      button("secondary", t("ui.room.keep_reading"), () => act("keep-reading")),
      button("primary", t("ui.room.take_to_assembly", { calls: more }), () => act("continue")),
    ),
    h("p", { class: "small muted" }, t("ui.room.keep_reading_hint")),
  );
}

function yourNotes(view) {
  if (!view.notes.length) return null;
  return h(
    "ul",
    { class: "notes" },
    view.notes.map((note) =>
      h("li", {}, h("strong", {}, t("ui.room.your_note", { n: note.after_round })), " ", note.text),
    ),
  );
}

function button(kind, label, onClick) {
  return h("button", { type: "button", class: kind, onClick }, label);
}
