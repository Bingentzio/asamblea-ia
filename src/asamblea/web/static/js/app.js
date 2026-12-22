// What every screen shares: the workspace, its projects and the current one.
// It imports no screen, so screens can import it without going in circles;
// main.js listens to its changes to redraw the menu.
import { api } from "./api.js";

export const app = {
  workspace: null,
  projects: [],
  projectId: null,
  // The last project open: sections of a project reach it from other screens.
  lastProjectId: null,
  section: "project", // Menu section of the current screen.
  // Closes what the current screen opened, and stops it drawing once the person has left.
  cleanup: null,
};

const listeners = [];

/** Call `listener` whenever the projects or the current project change. */
export function onAppChange(listener) {
  listeners.push(listener);
}

function changed() {
  for (const listener of listeners) listener();
}

export async function reloadProjects() {
  app.projects = await api.get(`/api/workspaces/${app.workspace.id}/projects`);
  changed();
}

export function setCurrentProject(projectId) {
  app.projectId = projectId;
  changed();
}
