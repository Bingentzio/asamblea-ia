// Libraries screen: groups of Markdown documents on a topic, reused in several projects.
//
// The documents stay in their folders: the app links a folder, reads it and indexes it,
// and never copies, edits or deletes a file. The folders are checked by themselves each
// time this screen opens; there is no "refresh" button.
import { api } from "../api.js";
import { shortDate } from "../dates.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { app } from "../app.js";
import { actions, createScreen } from "../screen.js";
import { t, tn } from "../texts.js";

export function showLibraries(main) {
  const screen = createScreen(main);
  const state = {
    libraries: null,
    openId: null, // the library shown on the right
    open: null, // { library, documents, missing_folders }
    error: null, // Reading them failed.
  };
  const run = actions(state, () => render());
  const form = { name: "", description: "", folder: "" };

  load();
  return () => screen.close();

  async function load() {
    try {
      state.libraries = await api.get(`/api/workspaces/${app.workspace.id}/libraries`);
      state.error = null;
      if (state.openId == null && state.libraries.length) state.openId = state.libraries[0].id;
      if (state.openId != null) await loadOpen();
    } catch (error) {
      state.error = error;
    }
    render();
  }

  async function loadOpen() {
    if (!state.libraries.some((l) => l.id === state.openId)) {
      state.openId = null;
      state.open = null;
      return;
    }
    try {
      state.open = await api.get(`/api/libraries/${state.openId}`);
    } catch (error) {
      // What stays on the screen is the one that did load: it is the open one again.
      state.openId = state.open?.library.id ?? null;
      throw error;
    }
  }

  // A change, then the libraries read again (also when it fails: something may have changed).
  function act(action) {
    return run(async () => {
      try {
        await action();
      } finally {
        await load();
      }
    });
  }

  function create(event) {
    event.preventDefault();
    act(async () => {
      const created = await api.post(`/api/workspaces/${app.workspace.id}/libraries`, {
        name: form.name,
        description: form.description,
      });
      Object.assign(form, { name: "", description: "" });
      state.openId = created.id;
    });
  }

  function addFolder(event) {
    event.preventDefault();
    act(async () => {
      // The library on the screen, not the one last clicked: its page may have failed to load.
      await api.post(`/api/libraries/${state.open.library.id}/folders`, { path: form.folder });
      form.folder = "";
    });
  }

  function removeFolder(path) {
    if (!confirm(t("ui.libraries.remove_folder_confirm", { path }))) return;
    act(() => api.post(`/api/libraries/${state.open.library.id}/folders/remove`, { path }));
  }

  function removeLibrary(library) {
    if (!confirm(t("ui.libraries.remove_confirm", { name: library.name }))) return;
    act(async () => {
      await api.delete(`/api/libraries/${library.id}`);
      state.openId = null;
    });
  }

  function setObsolete(document, obsolete) {
    act(() => api.put(`/api/library-documents/${document.id}/obsolete`, { obsolete }));
  }

  // --- drawing ----------------------------------------------------------------------------

  function render() {
    if (!state.libraries) {
      screen.drawWaiting(state.error, load);
      return;
    }
    screen.draw(
      h(
        "header",
        { class: "page-header" },
        h("div", {}, h("h1", {}, t("ui.libraries.title")), h("p", { class: "muted" }, t("ui.libraries.intro"))),
      ),
      state.actionError || state.error ? errorBox(state.actionError ?? state.error) : null,
      h(
        "div",
        { class: "columns" },
        h("div", { class: "library-main" }, state.open ? libraryCard(state.open) : emptyNote()),
        h("aside", { class: "side" }, libraryList(), newLibraryForm(), conversionNote()),
      ),
    );
  }

  function emptyNote() {
    return h("section", { class: "card" }, h("p", { class: "muted" }, t("ui.libraries.none")));
  }

  function libraryList() {
    if (!state.libraries.length) return null;
    return h(
      "section",
      { class: "card side-card" },
      h("h2", {}, t("ui.libraries.list")),
      h(
        "ul",
        { class: "library-list" },
        state.libraries.map((library) =>
          h(
            "li",
            {},
            h(
              "button",
              {
                type: "button",
                class: library.id === state.openId ? "library-item active" : "library-item",
                "aria-current": library.id === state.openId ? "true" : null,
                onClick: async () => {
                  state.openId = library.id;
                  await act(async () => {});
                },
              },
              h("strong", {}, library.name),
              h("small", { class: "muted" }, tn("ui.libraries.documents_count", library.documents, { count: library.documents })),
            ),
          ),
        ),
      ),
    );
  }

  function newLibraryForm() {
    const name = h("input", { type: "text", required: true, value: form.name, onInput: (e) => (form.name = e.target.value) });
    const description = h("input", {
      type: "text",
      value: form.description,
      onInput: (e) => (form.description = e.target.value),
    });
    return h(
      "form",
      { class: "card side-card", onSubmit: create },
      h("h2", {}, t("ui.libraries.new")),
      h("label", { class: "field" }, h("span", {}, t("ui.libraries.name")), name),
      h("label", { class: "field" }, h("span", {}, t("ui.libraries.description")), description),
      h("button", { type: "submit", class: "primary", disabled: state.busy }, t("ui.libraries.create")),
    );
  }

  function conversionNote() {
    return h(
      "section",
      { class: "card side-card" },
      h("h2", {}, t("ui.libraries.formats_title")),
      h("p", { class: "small muted" }, t("ui.libraries.formats")),
    );
  }

  function libraryCard({ library, documents, missing_folders }) {
    const folder = h("input", {
      type: "text",
      required: true,
      placeholder: t("ui.libraries.folder_placeholder"),
      value: form.folder,
      onInput: (e) => (form.folder = e.target.value),
    });
    return h(
      "section",
      { class: "card library" },
      h(
        "div",
        { class: "row-between" },
        h("div", {}, h("h2", {}, library.name), library.description ? h("p", { class: "muted" }, library.description) : null),
        h("button", { type: "button", class: "link", onClick: () => removeLibrary(library) }, t("ui.libraries.remove")),
      ),
      h("p", { class: "small muted" }, t("ui.libraries.untouched")),
      h("h3", {}, t("ui.libraries.folders")),
      library.folders.length
        ? h(
            "ul",
            { class: "folder-list" },
            library.folders.map((path) =>
              h(
                "li",
                {},
                h("code", {}, path),
                missing_folders.includes(path) ? h("span", { class: "badge draft" }, t("ui.libraries.folder_gone")) : null,
                h("button", { type: "button", class: "link", onClick: () => removeFolder(path) }, t("ui.libraries.remove_folder")),
              ),
            ),
          )
        : h("p", { class: "muted" }, t("ui.libraries.no_folders")),
      h(
        "form",
        { class: "inline-form", onSubmit: addFolder },
        h("label", { class: "field grow" }, h("span", {}, t("ui.libraries.add_folder")), folder),
        h("button", { type: "submit", class: "secondary", disabled: state.busy }, t("ui.libraries.link")),
      ),
      h("p", { class: "small muted" }, t("ui.libraries.skipped")),
      h("h3", {}, tn("ui.libraries.documents_count", documents.length, { count: documents.length })),
      documents.length ? documentTable(documents) : h("p", { class: "muted" }, t("ui.libraries.no_documents")),
    );
  }

  function documentTable(documents) {
    return h(
      "table",
      { class: "document-table" },
      h(
        "thead",
        {},
        h("tr", {}, h("th", {}, t("ui.libraries.document")), h("th", {}, t("ui.libraries.date")), h("th", {}, t("ui.libraries.obsolete"))),
      ),
      h(
        "tbody",
        {},
        documents.map((d) =>
          h(
            "tr",
            { class: d.obsolete ? "obsolete" : null },
            h("td", {}, h("strong", {}, d.title), h("br"), h("small", { class: "muted" }, d.path)),
            h("td", {}, shortDate(d.modified)),
            h(
              "td",
              {},
              h(
                "label",
                { class: "check" },
                h("input", { type: "checkbox", checked: d.obsolete, disabled: state.busy, onChange: (e) => setObsolete(d, e.target.checked) }),
                t("ui.libraries.obsolete_mark"),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

