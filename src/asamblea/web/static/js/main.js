// Entry point: loads the texts and the projects, and shows the screen the
// address asks for:
//   #/proyecto/3          project: convene an assembly
//   #/revision/7          the room, with the live debate
//   #/revision/7/acta     the minutes
//   #/conexiones          connections to the AI
import { api } from "./api.js";
import { app, onAppChange, reloadProjects } from "./app.js";
import { errorBox } from "./components.js";
import { h, mount } from "./dom.js";
import { loadTexts, t } from "./texts.js";
import { showConnections } from "./views/connections.js";
import { renderMenu } from "./views/menu.js";
import { showMap } from "./views/map/index.js";
import { showMinutes } from "./views/minutes/index.js";
import { showMinutesBook } from "./views/minutes-book.js";
import { showLibraries } from "./views/libraries.js";
import { showParticipants } from "./views/participants.js";
import { showProject } from "./views/project/index.js";
import { showRoom } from "./views/room/index.js";

onAppChange(renderMenu);

function route() {
  app.cleanup?.();
  app.cleanup = null;
  // A dialog belongs to the screen that opened it: leaving the screen closes it.
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  const main = document.getElementById("main");
  window.scrollTo(0, 0); // A new screen starts at its top.
  const hash = location.hash;
  const connections = hash === "#/conexiones";
  const participants = hash === "#/participantes";
  const libraries = hash === "#/bibliotecas";
  const room = hash.match(/^#\/revision\/(\d+)$/);
  const minutes = hash.match(/^#\/revision\/(\d+)\/acta$/);
  const map = hash.match(/^#\/revision\/(\d+)\/mapa$/);
  const project = hash.match(/^#\/proyecto\/(\d+)$/);
  const book = hash.match(/^#\/proyecto\/(\d+)\/actas$/);
  // No screen in the address: the first project not archived.
  const first = app.projects.find((p) => !p.archived);
  const elsewhere = connections || participants || libraries;
  if (!elsewhere && !room && !minutes && !map && !project && !book && first) {
    location.replace(`#/proyecto/${first.id}`);
    return; // The address changed: route() runs again.
  }
  // The menu is drawn once, knowing the screen. A review sets its project once loaded.
  app.section = connections
    ? "connections"
    : participants
      ? "participants"
      : libraries
        ? "libraries"
        : book
          ? "minutes_book"
          : "project";
  if (project || book) app.projectId = Number((project ?? book)[1]);
  // A review sets its project once loaded; with no screen at all there is none.
  else if (!room && !minutes && !map && !elsewhere) app.projectId = null;
  if (app.projectId) app.lastProjectId = app.projectId;
  // The project the menu leads back to may have been deleted meanwhile.
  if (!app.projects.some((p) => p.id === app.lastProjectId)) app.lastProjectId = null;
  renderMenu();
  if (connections) app.cleanup = showConnections(main);
  else if (participants) app.cleanup = showParticipants(main);
  else if (libraries) app.cleanup = showLibraries(main);
  else if (minutes) app.cleanup = showMinutes(main, Number(minutes[1]));
  else if (room) app.cleanup = showRoom(main, Number(room[1]));
  else if (map) app.cleanup = showMap(main, Number(map[1]));
  else if (project) app.cleanup = showProject(main, app.projectId);
  else if (book) app.cleanup = showMinutesBook(main, app.projectId);
  else mount(main, h("div", { class: "notice" }, t("ui.project.no_projects")));
  main.focus({ preventScroll: true });
}

// "Ir al contenido" moves the focus without touching the address: "#main" is not a screen,
// and the router would leave for the first project.
document.querySelector("a.skip")?.addEventListener("click", (event) => {
  event.preventDefault();
  document.getElementById("main").focus();
});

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

