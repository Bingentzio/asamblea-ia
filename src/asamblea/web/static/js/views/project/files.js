// What the participants will read: the files of the project's folders, as a tree.
//
// Each folder ticks or unticks everything inside it (half ticked when only part
// is). A search finds files anywhere; "Todo" and "Nada" tick or untick them all.
// The page keeps the choice; only the ticked paths travel when convening, so a
// few files out of thousands is a short list. The files are never touched.
import { errorBox, linkButton } from "../../components.js";
import { h } from "../../dom.js";
import { icon } from "../../icons.js";
import { t, tn } from "../../texts.js";

// With this many files or fewer, every folder starts open.
const OPEN_ALL_UP_TO = 25;
// Most search results drawn at once.
const MAX_RESULTS = 200;

// --- the choice, without drawing ------------------------------------------------------------

/** Folders as nested objects: { name, path, folders: Map, files: [{ path, name, size }] }. */
export function buildTree(files) {
  const root = { name: "", path: "", folders: new Map(), files: [] };
  for (const file of files) {
    const parts = file.path.split("/");
    let node = root;
    for (const part of parts.slice(0, -1)) {
      const path = node.path ? `${node.path}/${part}` : part;
      if (!node.folders.has(part)) node.folders.set(part, { name: part, path, folders: new Map(), files: [] });
      node = node.folders.get(part);
    }
    node.files.push({ ...file, name: parts.at(-1) });
  }
  return root;
}

function filesUnder(node) {
  return [...node.files, ...[...node.folders.values()].flatMap(filesUnder)];
}

/**
 * The ticked files that are sent, in order, while they fit; the rest are left out.
 * The same rule as the server's fit_to_budget.
 */
export function fitting(files, selected, budget) {
  let used = 0;
  const leftOut = [];
  const sent = [];
  for (const file of files) {
    if (!selected.has(file.path)) continue;
    if (used + file.size > budget) leftOut.push(file);
    else {
      used += file.size;
      sent.push(file);
    }
  }
  return { used, leftOut, sent };
}

/** Everything ticked when it fits; nothing when the folders hold more than fits, so the person chooses. */
export function firstChoice(files, budget) {
  const total = files.reduce((sum, f) => sum + f.size, 0);
  return total <= budget ? new Set(files.map((f) => f.path)) : new Set();
}

/**
 * After the project changes: the person's ticks stay, except for files that are gone.
 * Files that were not there before (a folder just added) come ticked if, with the
 * ticked ones, they fit whole; otherwise unticked, so the person chooses.
 *
 * With several folders each path starts with its folder's name, so adding a second
 * folder turns "app.py" into "code/app.py": both are taken as the same file.
 */
export function keptChoice(filesBefore, files, selected, budget) {
  const withoutFolder = (path) => path.slice(path.indexOf("/") + 1);
  const byPath = new Map();
  for (const f of filesBefore) {
    byPath.set(f.path, f.path);
    if (!byPath.has(withoutFolder(f.path))) byPath.set(withoutFolder(f.path), f.path);
  }
  const earlier = (path) => byPath.get(path) ?? byPath.get(withoutFolder(path));
  const next = new Set();
  const added = [];
  for (const f of files) {
    const old = earlier(f.path);
    if (old === undefined) added.push(f);
    else if (selected.has(old)) next.add(f.path);
  }
  const size = (list) => list.reduce((sum, f) => sum + f.size, 0);
  if (size(files.filter((f) => next.has(f.path))) + size(added) <= budget) added.forEach((f) => next.add(f.path));
  return next;
}

// --- drawing ----------------------------------------------------------------------------------

/**
 * ctx: { state, form, changed, redraw, readsFiles }. Reads state.files, state.tree,
 * state.folderOpen (only the folders the person opened or closed) and state.fileQuery;
 * changes form.selected. form.budget is what goes whole.
 *
 * With a connection whose speakers open files (Claude Code), the ticked files that
 * do not fit whole are not left out: speakers open them if they need them.
 */
export function filesBlock(ctx) {
  const { state, form } = ctx;
  const { files, filesError } = state;
  const budget = form.budget;
  const { used, leftOut } = fitting(files, form.selected, budget);
  const total = files.reduce((sum, f) => sum + f.size, 0);
  const onRequest = ctx.readsFiles() && leftOut.length > 0;
  const over = leftOut.length > 0 && !onRequest;

  return h(
    "section",
    { class: "side-block" },
    h("h2", {}, t("ui.project.send_title")),
    h("p", { class: "small muted" }, t("ui.project.send_explained")),
    filesError ? errorBox(filesError) : null,
    state.project.folders.length ? null : h("p", { class: "muted" }, t("ui.project.no_folders")),
    files.length > 0 && total > budget && !form.selected.size
      ? h("p", { class: "small notice warning" }, t("ui.project.too_big", { count: files.length, size: kb(total), budget: kb(budget) }))
      : null,
    files.length ? toolbar(ctx) : null,
    files.length ? h(
      "div",
      {
        class: "tree-box",
        onScroll: (event) => {
          state.filesScroll = event.target.scrollTop; // So a redraw keeps the place.
        },
      },
      state.fileQuery.trim() ? results(ctx) : h("ul", { class: "tree" }, children(ctx, state.tree)),
    ) : null,
    budget
      ? h(
          "div",
          { class: over ? "budget over" : "budget" },
          h("span", { class: "bar", "aria-hidden": "true" }, h("span", { class: "segment", style: `width:${Math.min(100, (100 * used) / budget)}%` })),
          h("span", { class: "small muted" }, t("ui.project.budget", { used: kb(used), budget: kb(budget) })),
        )
      : null,
    over
      ? h("p", { class: "small notice warning" }, t("ui.project.left_out", { count: leftOut.length, files: someNames(leftOut) }))
      : null,
    onRequest
      ? h("p", { class: "small notice" }, t("ui.project.on_request", { count: leftOut.length, files: someNames(leftOut) }))
      : null,
    state.withheld?.length
      ? h("p", { class: "small notice" }, t("ui.project.withheld", { count: state.withheld.length, files: someNames(state.withheld.map((path) => ({ path }))) }))
      : null,
    state.unread?.length
      ? h("p", { class: "small notice warning" }, t("ui.project.unread", { count: state.unread.length, files: someNames(state.unread.map((path) => ({ path }))) }))
      : null,
    h("p", { class: "small muted" }, t("ui.project.read_only")),
  );
}

function toolbar(ctx) {
  const { state, form } = ctx;
  return h(
    "div",
    { class: "files-toolbar" },
    h("input", {
      type: "search",
      id: "file-search",
      value: state.fileQuery,
      placeholder: t("ui.project.file_search"),
      "aria-label": t("ui.project.file_search"),
      onInput: (event) => {
        state.fileQuery = event.target.value;
        state.filesScroll = 0;
        ctx.redraw();
      },
    }),
    h(
      "div",
      { class: "row-between" },
      h("span", { class: "small muted" }, t("ui.project.files_count", { selected: form.selected.size, total: state.files.length })),
      h(
        "span",
        { class: "actions" },
        linkButton(t("ui.project.select_all"), () => setMany(ctx, state.files, true)),
        linkButton(t("ui.project.select_none"), () => setMany(ctx, state.files, false)),
      ),
    ),
  );
}

function children(ctx, node) {
  return [
    ...[...node.folders.values()].map((folder) => folderRow(ctx, folder)),
    ...node.files.map((file) => fileRow(ctx, file, file.name)),
  ];
}

function folderRow(ctx, folder) {
  const { state, form } = ctx;
  const inside = filesUnder(folder);
  const ticked = inside.filter((f) => form.selected.has(f.path)).length;
  const open = state.folderOpen.get(folder.path) ?? state.files.length <= OPEN_ALL_UP_TO;
  const box = h("input", {
    type: "checkbox",
    checked: ticked === inside.length,
    "aria-label": t("ui.project.whole_folder", { name: folder.path }),
    onChange: (event) => setMany(ctx, inside, event.target.checked),
  });
  box.indeterminate = ticked > 0 && ticked < inside.length;
  const size = inside.reduce((sum, f) => sum + f.size, 0);
  return h(
    "li",
    { class: "folder" },
    h(
      "div",
      { class: "tree-row" },
      box,
      h(
        "button",
        {
          type: "button",
          class: "folder-name",
          "aria-expanded": String(open),
          onClick: () => {
            state.folderOpen.set(folder.path, !open);
            ctx.redraw();
          },
        },
        h("span", { class: open ? "caret open" : "caret", "aria-hidden": "true" }, "▸"),
        icon("folder", 16),
        h("span", { class: "grow-text", title: folder.path }, folder.name),
      ),
      h("span", { class: "small muted" }, t("ui.project.folder_count", { selected: ticked, total: inside.length }), " · ", kb(size)),
    ),
    open ? h("ul", {}, children(ctx, folder)) : null,
  );
}

function fileRow(ctx, file, label) {
  const { form } = ctx;
  return h(
    "li",
    { class: "file" },
    h(
      "label",
      { class: "tree-row" },
      h("input", {
        type: "checkbox",
        checked: form.selected.has(file.path),
        onChange: (event) => setMany(ctx, [file], event.target.checked),
      }),
      h("span", { class: "mono grow-text", title: file.path }, label),
      file.kind ? h("span", { class: `file-kind kind-${file.kind}` }, t(`file_kinds.${file.kind}`)) : null,
      h("span", { class: "small muted" }, kb(file.size)),
    ),
  );
}

/** Search results: files anywhere whose path has the text, with their folder in sight. */
function results(ctx) {
  const { state } = ctx;
  const query = state.fileQuery.trim().toLowerCase();
  const found = state.files.filter((f) => f.path.toLowerCase().includes(query));
  if (!found.length) return h("p", { class: "small muted" }, t("ui.project.no_files_found"));
  return [
    h(
      "div",
      { class: "row-between small" },
      h("span", { class: "muted" }, tn("ui.project.files_found", found.length, { count: found.length })),
      h(
        "span",
        { class: "actions" },
        linkButton(t("ui.project.select_found"), () => setMany(ctx, found, true)),
        linkButton(t("ui.project.unselect_found"), () => setMany(ctx, found, false)),
      ),
    ),
    h("ul", { class: "tree flat" }, found.slice(0, MAX_RESULTS).map((f) => fileRow(ctx, f, f.path))),
    found.length > MAX_RESULTS ? h("p", { class: "small muted" }, t("ui.project.more_found", { count: found.length - MAX_RESULTS })) : null,
  ];
}

/** The first few paths, and "…" if there are more. */
function someNames(files, shown = 5) {
  const names = files.slice(0, shown).map((f) => f.path).join(", ");
  return files.length > shown ? `${names}, …` : names;
}

function setMany(ctx, files, ticked) {
  for (const file of files) {
    if (ticked) ctx.form.selected.add(file.path);
    else ctx.form.selected.delete(file.path);
  }
  ctx.changed();
}

const kb = (chars) => t("ui.common.kb", { n: Math.max(1, Math.round(chars / 1000)) });
