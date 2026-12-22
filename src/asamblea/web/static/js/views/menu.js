// Side menu: sections of the app and the projects of the workspace.
import { h, mount } from "../dom.js";
import { icon } from "../icons.js";
import { app, reloadProjects } from "../main.js";
import { t } from "../texts.js";
import { openProjectDialog } from "./project-dialog.js";

const SECTIONS = ["project", "participants", "libraries", "minutes_book", "connections"];
// Sections that work; the rest arrive in later phases.
const ADDRESSES = { connections: "#/conexiones" };

export function renderMenu() {
  const nav = document.getElementById("menu");
  if (!nav || !app.workspace) return;
  const projectHref = app.projectId ? `#/proyecto/${app.projectId}` : "#/";
  const active = app.projects.filter((p) => !p.archived);
  const archived = app.projects.filter((p) => p.archived);
  const href = (key) => (key === "project" ? projectHref : ADDRESSES[key]);
  const link = (key) => {
    const current = key === app.section;
    return h("a", { href: href(key), class: current ? "section active" : "section", "aria-current": current ? "page" : null },
      icon(key, 20), h("span", {}, t(`ui.menu.${key}`)));
  };
  mount(
    nav,
    h("div", { class: "brand" }, t("app.name")),
    h("div", { class: "workspace" }, t("ui.menu.workspace", { name: app.workspace.name })),
    h(
      "ul",
      { class: "sections" },
      SECTIONS.map((key) =>
        h(
          "li",
          {},
          href(key)
            ? link(key)
            : h("span", { class: "section disabled", "aria-disabled": "true" }, icon(key, 20),
                h("span", {}, t(`ui.menu.${key}`), h("small", {}, t("ui.menu.later")))),
        ),
      ),
    ),
    h("div", { class: "menu-title" }, t("ui.menu.my_projects")),
    h("ul", { class: "projects" }, active.map(projectLink)),
    h(
      "button",
      {
        type: "button",
        class: "link",
        onClick: () =>
          openProjectDialog(null, async (created) => {
            await reloadProjects();
            location.hash = `#/proyecto/${created.id}`;
          }),
      },
      t("ui.menu.new_project"),
    ),
    // Archived projects, apart and folded; open while one of them is on screen.
    archived.length
      ? h(
          "details",
          { class: "archived-projects", open: archived.some((p) => p.id === app.projectId) },
          h("summary", {}, t("ui.menu.archived", { count: archived.length })),
          h("ul", { class: "projects" }, archived.map(projectLink)),
        )
      : null,
  );
}

function projectLink(project) {
  const current = project.id === app.projectId;
  return h(
    "li",
    {},
    h("a", { href: `#/proyecto/${project.id}`, class: current ? "current" : null, "aria-current": current ? "true" : null }, project.name),
  );
}
