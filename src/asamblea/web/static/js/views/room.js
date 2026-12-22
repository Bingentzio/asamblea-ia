// The room: the live debate.
//
// The server sends an event each time something happens (someone takes the
// lectern, a statement is saved, a round ends...). The page then reloads the
// review and draws it again. Model text is always shown as plain text.
import { api } from "../api.js";
import { avatar, errorBox, stanceBadge, statementCard } from "../components.js";
import { h, mount } from "../dom.js";
import { icon } from "../icons.js";
import { setCurrentProject } from "../main.js";
import { t } from "../texts.js";

const REFRESH_EVENTS = [
  "connected",
  "statement_added",
  "proposal_ready",
  "round_finished",
  "awaiting_person",
  "interrupted",
  "minutes_ready",
  "stopped",
];

export function showRoom(main, reviewId) {
  const state = { view: null, project: null, current: null, error: null, actionError: null };
  const floor = { text: "", kind: "information" };
  let timer = null;

  const source = new EventSource(`/api/reviews/${reviewId}/events`);
  source.addEventListener("call_started", (event) => {
    state.current = JSON.parse(event.data);
    render();
  });
  for (const type of REFRESH_EVENTS) {
    source.addEventListener(type, () => {
      if (type === "stopped") state.current = null;
      scheduleRefresh();
    });
  }

  refresh();
  let alive = true; // False once the person leaves: late answers must not draw this screen.
  return () => {
    alive = false;
    source.close();
    clearTimeout(timer);
  };

  function scheduleRefresh() {
    clearTimeout(timer);
    timer = setTimeout(refresh, 120);
  }

  async function refresh() {
    try {
      state.view = await api.get(`/api/reviews/${reviewId}`);
      if (!state.project || state.project.id !== state.view.project_id) {
        state.project = await api.get(`/api/projects/${state.view.project_id}`);
        setCurrentProject(state.project.id);
      }
      if (!state.view.is_running) state.current = null;
      state.error = null;
    } catch (error) {
      state.error = error;
    }
    render();
  }

  async function act(path, body) {
    state.actionError = null;
    try {
      state.view = await api.post(`/api/reviews/${reviewId}/${path}`, body);
    } catch (error) {
      state.actionError = error;
    }
    render();
  }

  // --- helpers ---------------------------------------------------------------------------

  function speakerOf(id) {
    return state.view.speakers.find((s) => s.id === id);
  }

  function lastStanceOf(profileId) {
    const said = state.view.statements.filter((s) => s.profile_id === profileId);
    return said.length ? said[said.length - 1].stances[0]?.stance : null;
  }

  function atLectern() {
    const { view, current } = state;
    if (current?.profile_id) return { speaker: speakerOf(current.profile_id), preparing: true };
    if (current) return { secretary: true };
    // Between turns the last speaker stays at the lectern; once stopped, everyone sits down.
    if (!view.is_running) return null;
    const last = view.statements[view.statements.length - 1];
    return last ? { speaker: speakerOf(last.profile_id), statement: last } : null;
  }

  // --- pieces of the screen -------------------------------------------------------------

  function phases() {
    const { view } = state;
    const steps = [
      { key: "initial_reports", label: t("ui.room.phase_initial_reports") },
      { key: "proposal", label: t("ui.room.phase_proposal") },
      ...Array.from({ length: view.rounds_planned }, (_, i) => ({
        key: `round-${i + 1}`,
        label: t("ui.room.phase_round", { n: i + 1 }),
      })),
      { key: "minutes", label: t("ui.room.phase_minutes") },
    ];
    const currentKey =
      view.phase === "rounds" ? `round-${view.current_round}` : view.phase === "done" ? "minutes" : view.phase;
    const currentIndex = steps.findIndex((s) => s.key === currentKey);
    return h(
      "ol",
      { class: "phases", "aria-label": t("ui.room.phases_label") },
      steps.map((step, index) =>
        h(
          "li",
          {
            class: index < currentIndex || view.phase === "done" ? "done" : index === currentIndex ? "current" : null,
            "aria-current": index === currentIndex ? "step" : null,
          },
          step.label,
          index === currentIndex && view.is_running ? ` (${t("ui.room.in_progress")})` : null,
        ),
      ),
    );
  }

  function proposalText(item) {
    // Underline the text added by incorporated amendments. Splitting keeps it all as text.
    if (!item.proposal) return h("p", { class: "muted" }, t("ui.room.no_proposal"));
    const marks = item.amended_texts.filter((text) => text && item.proposal.includes(text));
    if (!marks.length) return h("p", {}, item.proposal);
    const pieces = [];
    let rest = item.proposal;
    while (rest) {
      const next = marks
        .map((text) => ({ text, at: rest.indexOf(text) }))
        .filter((m) => m.at >= 0)
        .sort((a, b) => a.at - b.at)[0];
      if (!next) {
        pieces.push(rest);
        break;
      }
      pieces.push(rest.slice(0, next.at), h("ins", {}, next.text));
      rest = rest.slice(next.at + next.text.length);
    }
    return h("p", {}, pieces);
  }

  function agendaAndProposal() {
    const { view } = state;
    const pending = view.amendments.filter((a) => a.status === "pending");
    const amended = view.items.some((i) => i.amended_texts.length);
    return h(
      "div",
      { class: "columns tight" },
      h(
        "section",
        { class: "card" },
        h("h2", {}, t("ui.room.agenda")),
        h(
          "ol",
          { class: "agenda-list" },
          view.items.map((item) =>
            h(
              "li",
              {},
              `${item.position}. ${item.title}`,
              item.outcome ? h("span", { class: `badge outcome-${item.outcome}` }, t(`outcomes.${item.outcome}`)) : null,
            ),
          ),
        ),
      ),
      h(
        "section",
        { class: "card" },
        h("h2", {}, t("ui.room.proposal")),
        view.items.map((item) =>
          h(
            "div",
            { class: "proposal" },
            view.items.length > 1 ? h("div", { class: "small muted" }, t("ui.room.item_number", { n: item.position })) : null,
            proposalText(item),
          ),
        ),
        amended ? h("p", { class: "small muted" }, t("ui.room.amended_note")) : null,
        pending.length
          ? h(
              "div",
              {},
              h("div", { class: "label small" }, t("ui.room.pending_amendments")),
              h(
                "ul",
                { class: "small" },
                pending.map((a) =>
                  h(
                    "li",
                    {},
                    t("ui.room.amendment_line", {
                      name: speakerOf(a.proposer_id)?.name ?? a.proposer_id,
                      old: a.old_text,
                      new: a.new_text,
                    }),
                  ),
                ),
              ),
            )
          : null,
      ),
    );
  }

  function hall() {
    const { view } = state;
    const lectern = atLectern();
    const seats = [...view.speakers, { id: "you", name: t("ui.room.you"), you: true }];
    const count = seats.length;
    return h(
      "section",
      { class: "hall", "aria-label": t("ui.room.hall_label") },
      h(
        "ul",
        { class: "seats" },
        seats.map((seat, index) => {
          // Seats on a semicircle, from left to right.
          const angle = Math.PI - (Math.PI * (index + 0.5)) / count;
          const x = 50 + 44 * Math.cos(angle);
          const y = 74 - 58 * Math.sin(angle);
          const away = !seat.you && lectern?.speaker?.id === seat.id;
          const mood = seat.you ? null : lastStanceOf(seat.id);
          return h(
            "li",
            { class: `seat${away ? " empty" : ""}${seat.you ? " you" : ""}`, style: `--x:${x}%;--y:${y}%` },
            seat.you
              ? h("span", { class: "avatar you", style: "--size:64px" }, t("ui.room.you"))
              : away
                ? h("span", { class: "avatar ghost", style: "--size:64px", "aria-hidden": "true" })
                : avatar(seat, { size: 64, mood }),
            h(
              "span",
              { class: "seat-name" },
              seat.you ? t("ui.room.your_seat") : away ? `${seat.name}, ${t("ui.room.at_lectern")}` : seat.name,
            ),
            mood ? h("span", { class: `seat-mood stance-${mood}` }, icon(mood, 13), t(`stances.${mood}`)) : null,
          );
        }),
      ),
      // Once the session is over nobody is at the lectern, and it is not drawn.
      lectern || !view.statements.length ? h("div", { class: "lectern" }, lecternContent(lectern)) : null,
      h(
        "div",
        { class: "table" },
        h("span", {}, h("strong", {}, t("ui.room.moderator")), h("small", {}, t("ui.room.gives_floor"))),
        h("span", {}, h("strong", {}, t("ui.room.secretary")), h("small", {}, t("ui.room.takes_minutes"))),
      ),
    );
  }

  function lecternContent(lectern) {
    if (!lectern) return h("p", { class: "muted" }, t("ui.room.nobody_yet"));
    if (lectern.secretary) return h("p", { class: "pulse" }, t("ui.room.secretary_writing"));
    const { speaker, statement, preparing } = lectern;
    if (!speaker) return null;
    if (preparing) {
      return h(
        "div",
        { class: "lectern-speaker" },
        avatar(speaker, { size: 96 }),
        h("p", { class: "pulse" }, t("ui.room.preparing", { name: speaker.name })),
      );
    }
    const stance = statement.stances[0];
    const target = stance?.target ? speakerOf(stance.target)?.name : null;
    return h(
      "div",
      { class: "lectern-speaker" },
      avatar(speaker, { size: 96, mood: stance?.stance }),
      h(
        "div",
        {},
        h("strong", {}, speaker.name),
        stance ? h("p", {}, stance.reason) : null,
        stance ? stanceBadge(stance.stance, target) : null,
      ),
    );
  }

  function personPanel() {
    const { view } = state;
    if (view.is_running) {
      return h(
        "div",
        { class: "notice live" },
        h("span", { class: "dot", "aria-hidden": "true" }),
        h("span", {}, t("ui.room.live"), " · ", t("ui.room.calls", { made: view.calls_made, estimated: view.estimated_calls })),
      );
    }
    if (view.status === "minutes_draft" || view.status === "approved") {
      return h(
        "div",
        { class: "notice" },
        h("a", { href: `#/revision/${view.id}/acta`, class: "button primary big" }, t("ui.room.see_minutes")),
      );
    }
    // Not running, not finished and not waiting for the person: it stopped somehow.
    if (view.status === "interrupted" || view.status === "running" || view.status === "convened") {
      const byLimit = view.stop_reason === "call_limit";
      return h(
        "div",
        { class: "notice error", role: "alert" },
        h(
          "div",
          {},
          h("strong", {}, t(view.status === "interrupted" ? "ui.room.interrupted" : "ui.room.not_running")),
          " ",
          byLimit
            ? t("ui.room.reason_call_limit")
            : view.stop_reason === "server_stopped"
              ? t("ui.room.reason_server_stopped")
              : view.stop_reason
                ? t("ui.room.reason_error", { detail: view.stop_reason })
                : null,
        ),
        h(
          "div",
          { class: "actions" },
          h("button", { type: "button", class: "secondary", onClick: () => act("adjourn") }, t("ui.room.adjourn")),
          byLimit
            ? h(
                "button",
                {
                  type: "button",
                  class: "primary",
                  onClick: async () => {
                    await act("call-limit", { max_calls: null });
                    if (!state.actionError) act("run");
                  },
                },
                t("ui.room.remove_limit"),
              )
            : h("button", { type: "button", class: "primary", onClick: () => act("run") }, t("ui.room.resume")),
        ),
      );
    }
    if (view.status === "awaiting_person") {
      const after = view.rounds_allowed;
      const text = h("textarea", {
        rows: 3,
        value: floor.text,
        "aria-label": t("ui.room.floor_label"),
        onInput: (event) => {
          floor.text = event.target.value;
        },
      });
      return h(
        "section",
        { class: "card person" },
        h("h2", {}, t("ui.room.awaiting_title", { n: after })),
        view.notes.length
          ? h(
              "ul",
              { class: "notes" },
              view.notes.map((note) =>
                h("li", {}, h("strong", {}, t("ui.room.your_note", { n: note.after_round })), " ", note.text),
              ),
            )
          : null,
        h("label", { class: "field" }, h("span", {}, t("ui.room.floor_label")), text),
        h(
          "div",
          { class: "chips", role: "radiogroup" },
          ["information", "correction"].map((kind) =>
            h(
              "button",
              {
                type: "button",
                class: "chip",
                role: "radio",
                "aria-checked": String(floor.kind === kind),
                "aria-pressed": String(floor.kind === kind),
                onClick: () => {
                  floor.kind = kind;
                  render();
                },
              },
              t(`ui.room.floor_${kind}`),
            ),
          ),
        ),
        h(
          "div",
          { class: "actions" },
          h(
            "button",
            {
              type: "button",
              class: "secondary",
              onClick: async () => {
                if (!floor.text.trim()) return;
                await act("floor", { text: floor.text.trim(), kind: floor.kind });
                if (!state.actionError) floor.text = "";
                render();
              },
            },
            t("ui.room.floor_send"),
          ),
          h(
            "button",
            {
              type: "button",
              class: "secondary",
              onClick: () => {
                if (confirm(t("ui.room.adjourn_confirm"))) act("adjourn");
              },
            },
            t("ui.room.adjourn"),
          ),
          h("button", { type: "button", class: "primary", onClick: () => act("continue") }, t("ui.room.continue", { n: after + 1 })),
        ),
      );
    }
    return null;
  }

  function statementsList() {
    const { view } = state;
    if (!view.statements.length) return null;
    const rounds = [...new Set(view.statements.map((s) => s.round))];
    return h(
      "section",
      { class: "statements" },
      h("h2", {}, t("ui.room.statements")),
      rounds.map((round) =>
        h(
          "div",
          { class: "round" },
          h("h3", {}, round === 0 ? t("ui.room.phase_initial_reports") : t("ui.room.round", { n: round })),
          view.statements.filter((s) => s.round === round).map((s) => statementCard(view, s)),
        ),
      ),
    );
  }

  // --- the screen ---------------------------------------------------------------------------

  function render() {
    if (!alive) return;
    if (!state.view) {
      mount(main, state.error ? errorBox(state.error, refresh) : h("p", { class: "muted" }, t("ui.common.loading")));
      return;
    }
    const { view, project } = state;
    mount(
      main,
      h(
        "header",
        { class: "page-header" },
        h(
          "div",
          {},
          h("div", { class: "muted" }, t("ui.room.of_project", { name: project?.name ?? "" })),
          h("h1", {}, view.question),
        ),
        view.connection_kind === "demo" ? h("span", { class: "badge demo" }, t("ui.common.demo_badge")) : null,
      ),
      phases(),
      state.error ? errorBox(state.error, refresh) : null,
      state.actionError ? errorBox(state.actionError) : null,
      personPanel(),
      agendaAndProposal(),
      hall(),
      statementsList(),
    );
  }
}
