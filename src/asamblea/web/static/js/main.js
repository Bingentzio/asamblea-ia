// Entry point: loads the texts and the projects, and shows the screen the
// address asks for:
//   #/proyecto/3          project: convene an assembly
//   #/revision/7          the room, with the live debate
//   #/revision/7/acta     the minutes
//   #/conexiones          connections to the AI
import { api } from "./api.js";
import { errorBox } from "./components.js";
import { h, mount } from "./dom.js";
import { loadTexts, t } from "./texts.js";
import { showConnections } from "./views/connections.js";
import { renderMenu } from "./views/menu.js";
import { showMinutes } from "./views/minutes/index.js";
import { showProject } from "./views/project/index.js";
import { showRoom } from "./views/room/index.js";

export const app = {
  workspace: null,
  projects: [],
  projectId: null,
  section: "project", // Menu section of the current screen.
  // Closes what the current screen opened, and stops it drawing once the person has left.
  cleanup: null,
};

export async function reloadProjects() {
  app.projects = await api.get(`/api/workspaces/${app.workspace.id}/projects`);
  renderMenu();
}

export function setCurrentProject(projectId) {
  app.projectId = projectId;
  renderMenu();
}

function route() {
  app.cleanup?.();
  app.cleanup = null;
  // A dialog belongs to the screen that opened it: leaving the screen closes it.
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  const main = document.getElementById("main");
  enter(main);
  const hash = location.hash;
  const connections = hash === "#/conexiones";
  const room = hash.match(/^#\/revision\/(\d+)$/);
  const minutes = hash.match(/^#\/revision\/(\d+)\/acta$/);
  const project = hash.match(/^#\/proyecto\/(\d+)$/);
  // No screen in the address: the first project not archived.
  const first = app.projects.find((p) => !p.archived);
  if (!connections && !room && !minutes && !project && first) {
    location.replace(`#/proyecto/${first.id}`);
    return; // The address changed: route() runs again.
  }
  // The menu is drawn once, knowing the screen. A review sets its project once loaded.
  app.section = connections ? "connections" : "project";
  if (project) app.projectId = Number(project[1]);
  else if (!room && !minutes && !connections) app.projectId = null;
  renderMenu();
  if (connections) app.cleanup = showConnections(main);
  else if (minutes) app.cleanup = showMinutes(main, Number(minutes[1]));
  else if (room) app.cleanup = showRoom(main, Number(room[1]));
  else if (project) app.cleanup = showProject(main, app.projectId);
  else mount(main, h("div", { class: "notice" }, t("ui.project.no_projects")));
  main.focus({ preventScroll: true });
}

// An unexpected error never leaves a blank screen: it is shown at the top.
function showUnexpected(error) {
  const main = document.getElementById("main");
  main.prepend(errorBox(error instanceof Error ? error : new Error(String(error)), () => location.reload()));
}
window.addEventListener("error", (event) => showUnexpected(event.error ?? event.message));
window.addEventListener("unhandledrejection", (event) => showUnexpected(event.reason));

async function boot() {
  try {
    await loadTexts();
    document.title = t("app.name");
    document.querySelector(".skip").textContent = t("ui.common.skip");
    document.getElementById("menu").setAttribute("aria-label", t("ui.menu.label"));
    [app.workspace] = await api.get("/api/workspaces");
    await reloadProjects();
    window.addEventListener("hashchange", route);
    route();
  } catch (error) {
    mount(document.getElementById("main"), errorBox(error, () => location.reload()));
  }
}

boot();

/**
 * A new screen comes in softly. Only for a moment after the route changes:
 * a screen drawn again on each live event must not move again.
 */
function enter(main) {
  main.classList.remove("entering");
  void main.offsetWidth; // Restart the animation when the class goes back.
  main.classList.add("entering");
  clearTimeout(enter.timer);
  enter.timer = setTimeout(() => main.classList.remove("entering"), 700);
}
