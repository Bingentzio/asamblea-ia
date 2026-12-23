// The form to create or change a profile: every field, or only a name and a free text.
import { avatar, modelName } from "../components.js";
import { h } from "../dom.js";
import { t } from "../texts.js";

export const CATEGORIES = ["development", "tech_leadership", "product", "risk", "business", "general", "warehouse", "games"];
const STUBBORNNESS = ["low", "medium", "high"];
export const MODELS = ["", "opus", "sonnet", "haiku"];
const FACE_STYLES = ["", "feminine", "masculine"];
// Kinds of material a profile can read; "all" includes every other.
const MATERIALS = ["all", "docs", "frontend", "backend", "tests", "config", "structure"];

const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);

/** The form's fields for a profile, or empty ones for a new profile. */
export function formOf(p, tagLabel) {
  return {
    name: p?.name ?? "",
    title: p?.title ?? "",
    role: p?.role ?? "",
    category: p?.category ?? "general",
    tags: (p?.tags ?? []).map(tagLabel).join(", "),
    concerns: p?.concerns ?? "",
    assignment: p?.assignment ?? "",
    red_line: p?.red_line ?? "",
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

/** What the server takes, from the form's fields. */
export function payload(form, tagSlug) {
  return {
    ...form,
    tags: form.tags.split(",").map((s) => s.trim()).filter(Boolean).map(tagSlug),
    review_focus: lines(form.review_focus),
    sources: lines(form.sources),
  };
}

/**
 * The form. ctx: { mode: "new" | "edit" | "free", form (its fields, changed as the person
 * types), redraw(), save(), cancel() }.
 */
export function profileForm(ctx) {
  return ctx.mode === "free" ? freeForm() : editForm();

  function input(key, label, { area = 0, hint = null, required = false } = {}) {
    const attrs = {
      value: ctx.form[key],
      required,
      onInput: (event) => (ctx.form[key] = event.target.value),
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
        { onChange: (event) => (ctx.form[key] = event.target.value) },
        options.map((o) => h("option", { value: o, selected: o === ctx.form[key] }, text(o))),
      ),
      hint ? h("small", { class: "muted" }, hint) : null,
    );
  }

  /** What the profile reads: several kinds can be ticked; none means only the question. */
  function materials() {
    const toggle = (kind, on) => {
      const chosen = new Set(ctx.form.reads);
      if (on) chosen.add(kind);
      else chosen.delete(kind);
      ctx.form.reads = MATERIALS.filter((m) => chosen.has(m));
      ctx.redraw();
    };
    const all = ctx.form.reads.includes("all");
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
              checked: ctx.form.reads.includes(kind),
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
          checked: ctx.form.web,
          onChange: (event) => {
            ctx.form.web = event.target.checked;
            ctx.redraw();
          },
        }),
        h("span", {}, t("ui.participants.fields.web")),
      ),
      ctx.form.web ? input("web_focus", t("ui.participants.fields.web_focus"), { area: 2, hint: t("ui.participants.fields.web_focus_hint") }) : null,
    ];
  }

  function faceRow() {
    return h(
      "div",
      { class: "panel-face" },
      avatar({ ...ctx.form, id: "draft" }, { size: 92 }),
      h(
        "button",
        {
          type: "button",
          onClick: () => {
            ctx.form.face_seed = `face-${Math.random().toString(36).slice(2, 10)}`;
            ctx.redraw();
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
              ctx.form.face_style = event.target.value;
              ctx.redraw();
            },
          },
          FACE_STYLES.map((s) => h("option", { value: s, selected: s === ctx.form.face_style }, t(`face_styles.${s || "any"}`))),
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
          ctx.save();
        },
      },
      h("h2", {}, ctx.mode === "new" ? t("ui.participants.new") : t("ui.participants.editing")),
      faceRow(),
      input("name", t(`${f}.name`), { required: true }),
      input("title", t(`${f}.title`), { hint: t(`${f}.title_hint`) }),
      input("role", t(`${f}.role`), { area: 2 }),
      select("category", t(`${f}.category`), CATEGORIES, (c) => t(`categories.${c}`)),
      input("tags", t(`${f}.tags`), { hint: t(`${f}.tags_hint`) }),
      input("concerns", t(`${f}.concerns`), { area: 2 }),
      input("assignment", t(`${f}.assignment`), { area: 2, hint: t(`${f}.assignment_hint`) }),
      input("red_line", t(`${f}.red_line`), { area: 2, hint: t(`${f}.red_line_hint`) }),
      input("review_focus", t(`${f}.review_focus`), { area: 4, hint: t(`${f}.one_per_line`) }),
      input("experience", t(`${f}.experience`), { area: 2 }),
      select("stubbornness", t(`${f}.stubbornness`), STUBBORNNESS, (s) => t(`stubbornness.${s}`)),
      input("sources", t(`${f}.sources`), { area: 2, hint: t(`${f}.one_per_line`) }),
      // A full model name from a YAML file is kept as one more choice, never shown as another.
      select("model", t(`${f}.model`), MODELS.includes(ctx.form.model) ? MODELS : [...MODELS, ctx.form.model], modelName),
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
          ctx.save();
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
          onClick: ctx.cancel,
        },
        t("ui.common.cancel"),
      ),
    );
  }
}
