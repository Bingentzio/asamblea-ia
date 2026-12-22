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
import { showMap } from "./views/map/index.js";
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
  window.scrollTo(0, 0); // A new screen starts at its top.
  const hash = location.hash;
  const connections = hash === "#/conexiones";
  const room = hash.match(/^#\/revision\/(\d+)$/);
  const minutes = hash.match(/^#\/revision\/(\d+)\/acta$/);
  const map = hash.match(/^#\/revision\/(\d+)\/mapa$/);
  const project = hash.match(/^#\/proyecto\/(\d+)$/);
  // No screen in the address: the first project not archived.
  const first = app.projects.find((p) => !p.archived);
  if (!connections && !room && !minutes && !map && !project && first) {
    location.replace(`#/proyecto/${first.id}`);
    return; // The address changed: route() runs again.
  }
  // The menu is drawn once, knowing the screen. A review sets its project once loaded.
  app.section = connections ? "connections" : "project";
  if (project) app.projectId = Number(project[1]);
  else if (!room && !minutes && !map && !connections) app.projectId = null;
  renderMenu();
  if (connections) app.cleanup = showConnections(main);
  else if (minutes) app.cleanup = showMinutes(main, Number(minutes[1]));
  else if (room) app.cleanup = showRoom(main, Number(room[1]));
  else if (map) app.cleanup = showMap(main, Number(map[1]));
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

