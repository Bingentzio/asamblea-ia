// The documents of the project's libraries, in the side column when convening. All go
// by default; the person can untick what has nothing to do with this question. Only
// the pieces that match the debate are sent, and only to those who read documents.
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";

export function libraryBlock({ state, form, redraw }) {
  const documents = (state.libraryDocuments ?? []).filter((d) => !d.obsolete);
  if (!documents.length) return null;
  const toggle = (id, ticked) => {
    if (ticked) form.excludedDocuments.delete(id);
    else form.excludedDocuments.add(id);
    redraw();
  };
  const ticked = documents.filter((d) => !form.excludedDocuments.has(d.id)).length;
  return h(
    "details",
    // Open while the person works in it: the screen is drawn again on every tick.
    { class: "card side-card library-docs", open: Boolean(state.libraryOpen),
      onToggle: (e) => (state.libraryOpen = e.target.open) },
    h("summary", {}, h("strong", {}, t("ui.project.library_documents")), " ",
      h("span", { class: "muted" }, tn("ui.project.library_ticked", ticked, { count: ticked, total: documents.length }))),
    h("p", { class: "small muted" }, t("ui.project.library_documents_hint")),
    h(
      "ul",
      { class: "plain-list" },
      documents.map((d) =>
        h(
          "li",
          {},
          h(
            "label",
            { class: "check" },
            h("input", { type: "checkbox", checked: !form.excludedDocuments.has(d.id), onChange: (e) => toggle(d.id, e.target.checked) }),
            h("span", {}, d.title, " ", h("small", { class: "muted" }, d.path)),
          ),
        ),
      ),
    ),
  );
}
