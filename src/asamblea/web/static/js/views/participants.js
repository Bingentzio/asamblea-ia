// Participants: the catalogue of profiles, and the panel to see, change or create one.
//
// Built-in profiles are read-only: they are duplicated to change them. Three ways to
// create one, all without AI: duplicate from the catalogue, fill in the form, or write a
// free text. A profile can also be exported and imported as a YAML file.
import { api } from "../api.js";
import { avatar, byName, errorBox, filterCards, modelName, profileCard, profileSearch, readsLabel } from "../components.js";
import { h } from "../dom.js";
import { createScreen } from "../screen.js";
import { t } from "../texts.js";
import { createTeamsTab } from "./teams-tab.js";

const CATEGORIES = ["development", "tech_leadership", "product", "risk", "business", "general", "warehouse", "games"];
const STUBBORNNESS = ["low", "medium", "high"];
const MODELS = ["", "opus", "sonnet", "haiku"];
const FACE_STYLES = ["", "feminine", "masculine"];
// Kinds of material a profile can read; "all" includes every other.
const MATERIALS = ["all", "docs", "frontend", "backend", "tests", "config", "structure"];

const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);

export function showParticipants(main) {
  const screen = createScreen(main);
  const state = {
    profiles: null,
    tags: [],
    category: "all",
    query: "", // search by name or role
    selected: null, // id of the profile in the panel
    mode: "view", // view | edit | new | free
    form: null,
    error: null,
    panelError: null,
    notice: null,
    tab: "profiles", // profiles | teams
  };
  const teamsTab = createTeamsTab(() => render());

  load();
  return () => screen.close();

  async function load(select) {
    try {
      const [profiles, tags] = await Promise.all([api.get("/api/profiles"), api.get("/api/tags")]);
      Object.assign(state, { profiles: profiles.sort(byName), tags, error: null });
      if (select) state.selected = select;
      if (!state.profiles.some((p) => p.id === state.selected)) state.selected = state.profiles[0]?.id ?? null;
    } catch (error) {
      state.error = error;
    }
    render();
  }

  function current() {
    return state.profiles.find((p) => p.id === state.selected);
  }
  function tagLabel(slug) {
    return state.tags.find((tag) => tag.slug === slug)?.label ?? slug;
  }
  function tagSlug(label) {
    return state.tags.find((tag) => tag.label.toLowerCase() === label.toLowerCase())?.slug ?? label;
  }

  function open(mode, profile = null) {
    state.mode = mode;
    state.panelError = null;
    state.notice = null;
    state.form = formOf(profile);
    render();
  }

  function formOf(p) {
    return {
      name: p?.name ?? "",
      title: p?.title ?? "",
      role: p?.role ?? "",
      category: p?.category ?? "general",
      tags: (p?.tags ?? []).map(tagLabel).join(", "),
      concerns: p?.concerns ?? "",
      review_focus: (p?.review_focus ?? []).join("\n"),
      experience: p?.experience ?? "",
      stubbornness: p?.stubbornness ?? "medium",
      sources: (p?.sources ?? []).join("\n"),
      model: p?.model ?? "",
      reads: [...(p?.reads ?? ["all"])],
      web: p?.web ?? false,
      web_focus: p?.web_focus ?? "",
      face_seed: p?.face_seed ?? `face-${Math.random().toString(36).slice(2, 10)}`,
      face_style: p?.face_style ?? "",
      pack: p?.pack ?? null,
    };
  }

  function payload(form) {
    return {
      ...form,
      tags: form.tags.split(",").map((s) => s.trim()).filter(Boolean).map(tagSlug),
      review_focus: lines(form.review_focus),
      sources: lines(form.sources),
    };
  }

  /** Run a change; show its error in the panel, or select what it returns. */
  async function act(change, notice = null) {
    try {
      const profile = await change();
      state.mode = "view";
      state.notice = notice;
      await load(profile?.id);
    } catch (error) {
      state.panelError = error;
      render();
    }
  }

  function save() {
    const body = payload(state.form);
    if (state.mode === "edit") act(() => api.put(`/api/profiles/${state.selected}`, body), t("ui.participants.saved"));
    else act(() => api.post("/api/profiles", body), t("ui.participants.created"));
  }

  function duplicate(profile) {
    act(() => api.post(`/api/profiles/${profile.id}/duplicate`), t("ui.participants.duplicated"));
  }

  async function remove(profile) {
    if (!confirm(t("ui.participants.confirm_delete", { name: profile.name }))) return;
    try {
      await api.delete(`/api/profiles/${profile.id}`);
      state.selected = null;
      state.notice = t("ui.participants.deleted", { name: profile.name });
      await load();
    } catch (error) {
      state.panelError = error;
      render();
    }
  }

  function importFile() {
    const input = h("input", { type: "file", accept: ".yaml,.yml,text/yaml" });
    input.addEventListener("change", async () => {
      const [file] = input.files;
      if (!file) return;
      const text = await file.text();
      act(() => api.post("/api/profiles/import", { text }), t("ui.participants.imported"));
    });
    input.click();
  }

  // --- the screen --------------------------------------------------------------------------

  function tabs() {
    return h(
      "div",
      { class: "chips tabs", role: "group", "aria-label": t("ui.participants.title") },
      ["profiles", "teams"].map((key) =>
        h(
          "button",
          {
            type: "button",
            class: "chip",
            "aria-pressed": String(state.tab === key),
            onClick: () => {
              state.tab = key;
              if (key === "teams") teamsTab.load();
              render();
            },
          },
          t(`ui.teams.tab_${key}`),
        ),
      ),
    );
  }

  function render() {
    if (!state.profiles) return screen.drawWaiting(state.error, () => load());
    if (state.tab === "teams") {
      return screen.draw(
        h(
          "header",
          { class: "page-header" },
          h("div", {}, h("h1", {}, t("ui.participants.title")), h("p", { class: "muted" }, t("ui.participants.subtitle"))),
        ),
        tabs(),
        teamsTab.draw(state.profiles),
      );
    }
    const shown = state.profiles.filter((p) => state.category === "all" || p.category === state.category);
    const list = h("ul", { class: "catalogue", "aria-label": t("ui.participants.catalogue") }, shown.map(card));
    const empty = h("p", { class: "muted", hidden: true }, t("ui.picker.nobody_found"));
    const search = (value) => {
      state.query = value;
      empty.hidden = filterCards(list, value) > 0;
    };
    const present = CATEGORIES.filter((c) => state.profiles.some((p) => p.category === c));
    screen.draw(
      h(
        "header",
        { class: "page-header" },
        h("div", {}, h("h1", {}, t("ui.participants.title")), h("p", { class: "muted" }, t("ui.participants.subtitle"))),
        h(
          "div",
          {},
          h("button", { type: "button", onClick: importFile }, t("ui.participants.import")),
          h("button", { type: "button", onClick: () => open("free") }, t("ui.participants.free_text")),
          h("button", { type: "button", class: "primary", onClick: () => open("new") }, t("ui.participants.new")),
        ),
      ),
      tabs(),
      h(
        "div",
        { class: "picker-filters" },
        profileSearch(state.query, search),
        h(
        "div",
        { class: "chips compact-chips", role: "group", "aria-label": t("ui.participants.filter") },
        ["all", ...present].map((key) =>
          h(
            "button",
            {
              type: "button",
              class: "chip",
              "aria-pressed": String(state.category === key),
              onClick: () => {
                state.category = key;
                render();
              },
            },
            key === "all" ? t("ui.picker.all") : t(`categories.${key}`),
          ),
        ),
      ),
      ),
      h(
        "div",
        { class: "participants-layout" },
        h("div", {}, list, empty),
        h("section", { class: "profile-panel", "aria-label": t("ui.participants.panel") }, panel()),
      ),
    );
    search(state.query);
  }

  function card(p) {
    const on = p.id === state.selected && state.mode !== "new" && state.mode !== "free";
    return profileCard(p, {
      on,
      onClick: () => {
        state.selected = p.id;
        state.mode = "view";
        state.panelError = null;
        state.notice = null;
        render();
        // On a narrow screen the panel is above the catalogue: bring it into view.
        if (matchMedia("(max-width: 900px)").matches) main.querySelector(".profile-panel")?.scrollIntoView();
      },
    });
  }


  function panel() {
    const top = [
      state.notice ? h("p", { class: "notice", role: "status" }, state.notice) : null,
      state.panelError ? errorBox(state.panelError) : null,
    ];
    if (state.mode === "free") return [...top, freeForm()];
    if (state.mode === "new" || state.mode === "edit") return [...top, editForm()];
    const p = current();
    return p ? [...top, profileView(p)] : top;
  }

  function profileView(p) {
    const field = (label, value) => (value ? [h("dt", {}, label), h("dd", {}, value)] : null);
    const list = (label, items) =>
      items.length ? [h("dt", {}, label), h("dd", {}, h("ul", {}, items.map((i) => h("li", {}, i))))] : null;
    const kind = [t(`categories.${p.category}`), ...p.tags.map(tagLabel)].join(" · ");
    return [
      h(
        "div",
        { class: "panel-face" },
        avatar(p, { size: 64 }),
        h(
          "div",
          {},
          h("h2", {}, p.name),
          h("p", { class: "muted small" }, [p.title, p.is_builtin ? t("ui.participants.builtin") : t("ui.participants.yours")].filter(Boolean).join(" · ")),
        ),
      ),
      modelChooser(p),
      p.role ? h("p", { class: "panel-role" }, p.role) : null,
      h(
        "dl",
        { class: "profile-fields" },
        field(t("ui.participants.fields.reads"), readsLabel(p)),
        p.web && p.web_focus ? field(t("ui.participants.fields.web_focus"), p.web_focus) : null,
        field(t("ui.participants.fields.kind"), kind),
        field(t("ui.participants.fields.concerns"), p.concerns),
        list(t("ui.participants.fields.review_focus"), p.review_focus),
        field(t("ui.participants.fields.experience"), p.experience),
        field(t("ui.participants.fields.stubbornness"), t(`stubbornness.${p.stubbornness}`)),
        list(t("ui.participants.fields.sources"), p.sources),
      ),
      p.is_builtin ? h("p", { class: "small muted" }, t("ui.participants.builtin_note")) : null,
      h(
        "div",
        { class: "panel-actions" },
        p.is_builtin
          ? h("button", { type: "button", class: "primary", onClick: () => duplicate(p) }, t("ui.participants.duplicate_to_change"))
          : h("button", { type: "button", class: "primary", onClick: () => open("edit", p) }, t("ui.participants.edit")),
        p.is_builtin ? null : h("button", { type: "button", onClick: () => duplicate(p) }, t("ui.participants.duplicate")),
        h("a", { class: "button", href: `/api/profiles/${p.id}/file`, download: "" }, t("ui.participants.export")),
        p.is_builtin ? null : h("button", { type: "button", class: "link danger", onClick: () => remove(p) }, t("ui.participants.delete")),
      ),
    ];
  }

  /** The model is changed here at once; a built-in profile gets a copy that has it. */
  function modelChooser(p) {
    const choices = MODELS.includes(p.model) ? MODELS : [...MODELS, p.model];
    return h(
      "label",
      { class: "panel-model" },
      h("span", { class: "label" }, t("ui.participants.fields.model")),
      h(
        "select",
        {
          onChange: (event) => {
            const model = event.target.value;
            const notice = p.is_builtin ? t("ui.participants.model_copy") : t("ui.participants.model_saved");
            act(() => api.put(`/api/profiles/${p.id}/model`, { model }), notice);
          },
        },
        choices.map((m) => h("option", { value: m, selected: m === p.model }, modelName(m))),
      ),
    );
  }

  function input(key, label, { area = 0, hint = null, required = false } = {}) {
    const attrs = {
      value: state.form[key],
      required,
      onInput: (event) => (state.form[key] = event.target.value),
    };
    return h(
      "label",
      { class: "form-field" },
      h("span", { class: "label" }, label),
      area ? h("textarea", { ...attrs, rows: area }) : h("input", { ...attrs, type: "text" }),
      hint ? h("small", { class: "muted" }, hint) : null,
    );
  }

  function select(key, label, options, text, hint = null) {
    return h(
      "label",
      { class: "form-field" },
      h("span", { class: "label" }, label),
      h(
        "select",
        { onChange: (event) => (state.form[key] = event.target.value) },
        options.map((o) => h("option", { value: o, selected: o === state.form[key] }, text(o))),
      ),
      hint ? h("small", { class: "muted" }, hint) : null,
    );
  }

  /** What the profile reads: several kinds can be ticked; none means only the question. */
  function materials() {
    const toggle = (kind, on) => {
      const chosen = new Set(state.form.reads);
      if (on) chosen.add(kind);
      else chosen.delete(kind);
      state.form.reads = MATERIALS.filter((m) => chosen.has(m));
      render();
    };
    const all = state.form.reads.includes("all");
    return h(
      "fieldset",
      { class: "form-field materials" },
      h("legend", { class: "label" }, t("ui.participants.fields.reads")),
      h(
        "div",
        { class: "material-options" },
        MATERIALS.map((kind) =>
          h(
            "label",
            { class: "form-check" },
            h("input", {
              type: "checkbox",
              checked: state.form.reads.includes(kind),
              disabled: all && kind !== "all",
              onChange: (event) => toggle(kind, event.target.checked),
            }),
            h("span", {}, t(`reads.${kind}`)),
          ),
        ),
      ),
      h("small", { class: "muted" }, t("ui.participants.fields.reads_hint")),
    );
  }

  /** Whether it searches the internet and, if so, what for. */
  function webFields() {
    return [
      h(
        "label",
        { class: "form-check" },
        h("input", {
          type: "checkbox",
          checked: state.form.web,
          onChange: (event) => {
            state.form.web = event.target.checked;
            render();
          },
        }),
        h("span", {}, t("ui.participants.fields.web")),
      ),
      state.form.web ? input("web_focus", t("ui.participants.fields.web_focus"), { area: 2, hint: t("ui.participants.fields.web_focus_hint") }) : null,
    ];
  }

  function faceRow() {
    return h(
      "div",
      { class: "panel-face" },
      avatar({ ...state.form, id: "draft" }, { size: 92 }),
      h(
        "button",
        {
          type: "button",
          onClick: () => {
            state.form.face_seed = `face-${Math.random().toString(36).slice(2, 10)}`;
            render();
          },
        },
        t("ui.participants.other_face"),
      ),
      h(
        "label",
        { class: "form-field" },
        h("span", { class: "label" }, t("ui.participants.fields.face_style")),
        h(
          "select",
          {
            onChange: (event) => {
              state.form.face_style = event.target.value;
              render();
            },
          },
          FACE_STYLES.map((s) => h("option", { value: s, selected: s === state.form.face_style }, t(`face_styles.${s || "any"}`))),
        ),
      ),
    );
  }

  function editForm() {
    const f = "ui.participants.fields";
    return h(
      "form",
      {
        class: "profile-form",
        onSubmit: (event) => {
          event.preventDefault();
          save();
        },
      },
      h("h2", {}, state.mode === "new" ? t("ui.participants.new") : t("ui.participants.editing")),
      faceRow(),
      input("name", t(`${f}.name`), { required: true }),
      input("title", t(`${f}.title`), { hint: t(`${f}.title_hint`) }),
      input("role", t(`${f}.role`), { area: 2 }),
      select("category", t(`${f}.category`), CATEGORIES, (c) => t(`categories.${c}`)),
      input("tags", t(`${f}.tags`), { hint: t(`${f}.tags_hint`) }),
      input("concerns", t(`${f}.concerns`), { area: 2 }),
      input("review_focus", t(`${f}.review_focus`), { area: 4, hint: t(`${f}.one_per_line`) }),
      input("experience", t(`${f}.experience`), { area: 2 }),
      select("stubbornness", t(`${f}.stubbornness`), STUBBORNNESS, (s) => t(`stubbornness.${s}`)),
      input("sources", t(`${f}.sources`), { area: 2, hint: t(`${f}.one_per_line`) }),
      // A full model name from a YAML file is kept as one more choice, never shown as another.
      select("model", t(`${f}.model`), MODELS.includes(state.form.model) ? MODELS : [...MODELS, state.form.model], modelName),
      materials(),
      webFields(),
      formButtons(),
    );
  }

  /** Only a name and a free text: what the profile cares about, in the person's words. */
  function freeForm() {
    return h(
      "form",
      {
        class: "profile-form",
        onSubmit: (event) => {
          event.preventDefault();
          save();
        },
      },
      h("h2", {}, t("ui.participants.free_text")),
      h("p", { class: "small muted" }, t("ui.participants.free_text_hint")),
      faceRow(),
      input("name", t("ui.participants.fields.name"), { required: true }),
      input("role", t("ui.participants.free_text_label"), { area: 7 }),
      formButtons(),
    );
  }

  function formButtons() {
    return h(
      "div",
      { class: "panel-actions" },
      h("button", { type: "submit", class: "primary" }, t("ui.common.save")),
      h(
        "button",
        {
          type: "button",
          class: "link",
          onClick: () => {
            state.mode = "view";
            state.panelError = null;
            render();
          },
        },
        t("ui.common.cancel"),
      ),
    );
  }
}
