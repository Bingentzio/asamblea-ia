// Side menu: sections of the app and the projects of the workspace.
import { h, mount, svg } from "../dom.js";
import { icon } from "../icons.js";
import { app } from "../app.js";
import { t } from "../texts.js";
import { openNewProject } from "./project-dialog.js";

// What belongs to a project, under its name; and what all the projects share.
const PROJECT_SECTIONS = ["project", "minutes_book"];
const SHARED_SECTIONS = ["participants", "libraries", "connections"];
const ADDRESSES = {
  project: (id) => `#/proyecto/${id}`,
  minutes_book: (id) => `#/proyecto/${id}/actas`,
  participants: () => "#/participantes",
  libraries: () => "#/bibliotecas",
  connections: () => "#/conexiones",
};

// Whether the person opened the archived projects: the menu is drawn again often.
let archivedOpen = false;

export function renderMenu() {
  const nav = document.getElementById("menu");
  if (!nav || !app.workspace) return;
  const active = app.projects.filter((p) => !p.archived);
  const archived = app.projects.filter((p) => p.archived);
  // The project open, or the one open last, or else the first: its sections show under it.
  const openId = app.projectId ?? app.lastProjectId ?? active[0]?.id ?? null;
  const link = (key, projectId = openId, size = 20) => {
    const current = key === app.section && (!PROJECT_SECTIONS.includes(key) || projectId === app.projectId);
    return h(
      "a",
      { href: ADDRESSES[key](projectId), class: current ? "section active" : "section", "aria-current": current ? "page" : null },
      icon(key, size),
      h("span", {}, t(`ui.menu.${key}`)),
    );
  };
  // In the list, only the project in use (or used last) shows its sections.
  const inUse = app.projectId ?? app.lastProjectId ?? null;
  const projectLink = (project) => {
    const open = project.id === inUse;
    const current = project.id === app.projectId;
    return h(
      "li",
      { class: open ? "open" : null },
      h(
        "a",
        { href: ADDRESSES.project(project.id), class: "project-name", "aria-current": current ? "true" : null },
        h("span", { class: "project-caret", "aria-hidden": "true" }, open ? "▾" : "▸"),
        h("span", { class: "project-title" }, project.name),
      ),
      open ? h("ul", { class: "project-sections" }, PROJECT_SECTIONS.map((key) => h("li", {}, link(key, project.id, 16)))) : null,
    );
  };
  mount(
    nav,
    h(
      "div",
      { class: "brand" },
      brandMark(),
      h("span", { class: "brand-name" }, t("app.name"), h("small", { class: "brand-motto" }, t("ui.menu.motto"))),
    ),
    h("div", { class: "workspace" }, t("ui.menu.workspace", { name: app.workspace.name })),
    // On a narrow screen: one bar with every section, the project's ones first.
    h(
      "ul",
      { class: "sections narrow-bar" },
      [...(openId ? PROJECT_SECTIONS : []), ...SHARED_SECTIONS].map((key) => h("li", {}, link(key))),
    ),
    h("ul", { class: "sections shared-sections" }, SHARED_SECTIONS.map((key) => h("li", {}, link(key)))),
    h("div", { class: "menu-title" }, t("ui.menu.my_projects")),
    h("ul", { class: "projects" }, active.map(projectLink)),
    h("button", { type: "button", class: "link new-project", onClick: openNewProject }, t("ui.menu.new_project")),
    // Archived projects, apart and folded; open while one of them is on screen.
    archived.length
      ? h(
          "details",
          {
            class: "archived-projects",
            open: archivedOpen || archived.some((p) => p.id === app.projectId),
            onToggle: (event) => {
              archivedOpen = event.target.open;
            },
          },
          h("summary", {}, t("ui.menu.archived", { count: archived.length })),
          h("ul", { class: "projects" }, archived.map(projectLink)),
        )
      : null,
    themeSwitch(),
  );
}

/** The logo: seats in a semicircle around the lectern, drawn like the hall. */
function brandMark() {
  const seats = [
    [5, 17],
    [8.5, 9.5],
    [16, 5],
    [23.5, 9.5],
    [27, 17],
  ];
  return svg(
    "svg",
    { class: "brand-mark", width: 32, height: 32, viewBox: "0 0 32 32", "aria-hidden": "true" },
    svg("rect", { x: 0.5, y: 0.5, width: 31, height: 31, rx: 9, class: "brand-bg" }),
    ...seats.map(([cx, cy]) => svg("circle", { cx, cy, r: 2.6, class: "brand-seat" })),
    svg("rect", { x: 12, y: 18, width: 8, height: 9, rx: 1.5, class: "brand-lectern" }),
  );
}

/** Light, dark or as the system: three buttons, each with its icon and its name. */
function themeSwitch() {
  const chosen = window.asambleaTheme.chosen();
  const buttons = ["auto", "light", "dark"].map((choice) =>
    h(
      "button",
      {
        type: "button",
        "aria-pressed": String(choice === chosen),
        onClick: (event) => {
          window.asambleaTheme.choose(choice);
          for (const b of buttons) b.setAttribute("aria-pressed", String(b === event.currentTarget));
        },
      },
      icon({ auto: "auto", light: "sun", dark: "moon" }[choice], 15),
      h("span", {}, t(`ui.menu.theme_${choice}`)),
    ),
  );
  return h("div", { class: "theme-switch", role: "group", "aria-label": t("ui.menu.theme") }, buttons);
}
