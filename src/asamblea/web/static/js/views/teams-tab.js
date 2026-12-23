// Teams, in Participantes: groups of profiles convened with one click. They are made here,
// for the whole workspace; each project chooses which ones it uses in «Editar proyecto».
import { api } from "../api.js";
import { actions } from "../screen.js";
import { app } from "../app.js";
import { avatar, byName, errorBox, filterCards, profileCard, profileSearch } from "../components.js";
import { h } from "../dom.js";
import { t } from "../texts.js";

// As many as speakers in a review.
const MAX_MEMBERS = 8;

/** The teams tab. `profiles` is the catalogue; `redraw` draws the whole screen again. */
export function createTeamsTab(redraw) {
  const state = {
    teams: null,
    error: null,
    editing: null, // { id: number | null, name, profile_ids }: the team being made or changed.
    notice: null,
    query: "",
  };
  const run = actions(state, () => redraw());

  async function load() {
    try {
      state.teams = await api.get(`/api/workspaces/${app.workspace.id}/teams`);
      state.error = null;
    } catch (error) {
      state.error = error;
    }
    redraw();
  }

  function edit(team = null) {
    state.editing = team
      ? { id: team.id, name: team.name, profile_ids: [...team.profile_ids] }
      : { id: null, name: "", profile_ids: [] };
    state.actionError = null;
    state.notice = null;
    redraw();
  }

  function save() {
    const e = state.editing;
    run(async () => {
      const body = { name: e.name, profile_ids: e.profile_ids };
      if (e.id) await api.put(`/api/teams/${e.id}`, body);
      else await api.post(`/api/workspaces/${app.workspace.id}/teams`, body);
      state.editing = null;
      state.notice = t("ui.teams.saved");
      await load();
    });
  }

  function remove(team) {
    if (!confirm(t("ui.teams.remove_confirm", { name: team.name }))) return;
    run(async () => {
      await api.delete(`/api/teams/${team.id}`);
      if (state.editing?.id === team.id) state.editing = null;
      await load();
    });
  }

  function toggle(id) {
    const ids = state.editing.profile_ids;
    if (ids.includes(id)) ids.splice(ids.indexOf(id), 1);
    else if (ids.length < MAX_MEMBERS) ids.push(id);
    redraw();
  }

  /** The tab's content: the teams on one side, the one being made or changed on the other. */
  function draw(profiles) {
    if (!state.teams) return state.error ? errorBox(state.error, load) : h("p", { class: "muted" }, t("ui.common.loading"));
    const byId = new Map(profiles.map((p) => [p.id, p]));
    return h(
      "div",
      { class: "participants-layout teams-layout" },
      h(
        "div",
        { class: "teams-list" },
        h("p", { class: "muted" }, t("ui.teams.intro")),
        state.notice ? h("p", { class: "notice", role: "status" }, state.notice) : null,
        state.error ? errorBox(state.error) : null,
        state.actionError && !state.editing ? errorBox(state.actionError) : null,
        state.teams.length
          ? h("ul", { class: "team-cards" }, state.teams.map((team) => teamCard(team, byId)))
          : h("p", { class: "muted" }, t("ui.teams.none")),
      ),
      h(
        "section",
        { class: "profile-panel", "aria-label": t("ui.teams.tab_teams") },
        state.editing
          ? teamForm(profiles)
          : h("button", { type: "button", class: "primary", onClick: () => edit() }, t("ui.teams.new")),
      ),
    );
  }

  function teamCard(team, byId) {
    const members = team.profile_ids.map((id) => byId.get(id)).filter(Boolean);
    const on = state.editing?.id === team.id;
    return h(
      "li",
      { class: on ? "team-card on" : "team-card" },
      h("h3", {}, team.name),
      h(
        "ul",
        { class: "team-faces" },
        members.map((p) => h("li", { title: `${p.name}, ${p.title ?? ""}` }, avatar(p, { size: 34 }), h("span", {}, p.name))),
      ),
      h("small", { class: "muted" }, team.projects.length ? t("ui.teams.used_in", { projects: team.projects.join(", ") }) : t("ui.teams.used_nowhere")),
      h(
        "div",
        { class: "book-actions" },
        h("button", { type: "button", class: "link small", onClick: () => edit(team) }, t("ui.teams.edit")),
        h("button", { type: "button", class: "link small danger-text", onClick: () => remove(team) }, t("ui.teams.remove")),
      ),
    );
  }

  function teamForm(profiles) {
    const e = state.editing;
    const sorted = [...profiles].sort(byName);
    const list = h(
      "ul",
      { class: "catalogue team-picker" },
      sorted.map((p) => profileCard(p, { on: e.profile_ids.includes(p.id), onClick: () => toggle(p.id) })),
    );
    const search = (value) => {
      state.query = value;
      filterCards(list, value);
    };
    queueMicrotask(() => filterCards(list, state.query));
    return h(
      "form",
      {
        class: "team-form",
        onSubmit: (event) => {
          event.preventDefault();
          save();
        },
      },
      h("h2", {}, e.id ? t("ui.teams.edit_title") : t("ui.teams.new_title")),
      state.actionError ? errorBox(state.actionError) : null,
      h(
        "label",
        { class: "field" },
        h("span", {}, t("ui.teams.name")),
        h("input", {
          type: "text",
          value: e.name,
          placeholder: t("ui.teams.name_placeholder"),
          required: true,
          onInput: (event) => (e.name = event.target.value),
        }),
      ),
      h(
        "div",
        { class: "team-members-head" },
        h("span", { class: "label" }, t("ui.teams.members")),
        h("small", { class: "muted", "aria-live": "polite" }, t("ui.teams.members_count", { count: e.profile_ids.length, max: MAX_MEMBERS })),
      ),
      profileSearch(state.query, search),
      list,
      h(
        "div",
        { class: "form-buttons" },
        h("button", { type: "submit", class: "primary" }, t("ui.common.save")),
        h("button", { type: "button", class: "link", onClick: () => ((state.editing = null), redraw()) }, t("ui.common.cancel")),
      ),
    );
  }

  return { load, draw };
}
