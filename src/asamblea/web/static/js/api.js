// Calls to the local server. Requests that change data carry the X-Asamblea
// header; the server rejects them without it (protection against other sites).

import { t } from "./texts.js";

function messageOf(status, detail) {
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  // A list comes from the server's form checks: their texts are not translated.
  if (Array.isArray(detail)) return t("ui.common.invalid_data");
  return `${t("ui.common.error")} (HTTP ${status})`;
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(messageOf(status, detail));
    this.status = status;
    this.detail = detail;
  }
}

async function request(method, path, body) {
  const options = { method, headers: {} };
  if (method !== "GET") options.headers["X-Asamblea"] = "1";
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const hasJson = response.status !== 204 && response.headers.get("content-type")?.includes("json");
  const data = hasJson ? await response.json() : null;
  if (!response.ok) throw new ApiError(response.status, data?.detail);
  return data;
}

export const api = {
  get: (path) => request("GET", path),
  post: (path, body) => request("POST", path, body ?? {}),
  put: (path, body) => request("PUT", path, body),
  delete: (path, body) => request("DELETE", path, body),
};
