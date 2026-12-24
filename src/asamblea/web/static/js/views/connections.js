// Connections screen: which AI the participants debate with.
//
// For now the demo and Claude Code. A Claude Code connection shows who is
// signed in (as the official program says), the command to sign in from a
// terminal, and a button to test it with one small call. The app never asks for
// or stores credentials: it only keeps the folder of the session.
import { api } from "../api.js";
import { errorBox } from "../components.js";
import { h } from "../dom.js";
import { app } from "../app.js";
import { actions, createScreen } from "../screen.js";
import { t } from "../texts.js";

const MODELS = ["default", "sonnet", "opus", "haiku"];

export function showConnections(main) {
  const screen = createScreen(main);
  const state = {
    connections: null,
    accounts: {}, // id -> { loading, data, error }
    tests: {}, // id -> { running, result, error }
    copied: null, // id whose command was just copied
    error: null, // Reading them failed.
  };
  const run = actions(state, () => render());
  const form = { name: "", model: "default", config_dir: "" };

  load();
  return () => screen.close();

  async function load() {
    try {
      state.connections = await api.get(`/api/workspaces/${app.workspace.id}/connections`);
      state.error = null;
      for (const connection of state.connections) {
        if (connection.kind === "claude_code") loadAccount(connection.id);
      }
    } catch (error) {
      state.error = error;
    }
    render();
  }

  async function loadAccount(id) {
    state.accounts[id] = { loading: true };
    render();
    try {
      state.accounts[id] = { data: await api.get(`/api/connections/${id}/account`) };
    } catch (error) {
      state.accounts[id] = { error };
    }
    render();
  }

  async function test(id) {
    state.tests[id] = { running: true };
    render();
    try {
      state.tests[id] = { result: await api.post(`/api/connections/${id}/check`) };
    } catch (error) {
      state.tests[id] = { error };
    }
    render();
  }

  function remove(connection) {
    if (!confirm(t("ui.connections.remove_confirm", { name: connection.name }))) return;
    run(async () => {
      await api.delete(`/api/connections/${connection.id}`);
      await load();
    });
  }

  function add(event) {
    event.preventDefault();
    run(async () => {
      await api.post(`/api/workspaces/${app.workspace.id}/connections`, {
        name: form.name,
        model: form.model,
        config_dir: form.config_dir.trim() || null,
      });
      Object.assign(form, { name: "", model: "default", config_dir: "" });
      await load();
    });
  }

  async function copy(connection) {
    try {
      await navigator.clipboard.writeText(connection.login_command);
      state.copied = connection.id;
      // "Copiado" for a moment, then the button is "Copiar" again.
      setTimeout(() => {
        if (state.copied === connection.id) {
          state.copied = null;
          render();
        }
      }, 2000);
    } catch {
      state.copied = null; // No clipboard (plain http on another host): the command is in sight.
    }
    render();
  }

  // --- drawing ----------------------------------------------------------------------------

  function render() {
    if (!state.connections) {
      screen.drawWaiting(state.error, load);
      return;
    }
    screen.draw(
      h(
        "header",
        { class: "page-header" },
        h("div", {}, h("h1", {}, t("ui.connections.title")), h("p", { class: "muted" }, t("ui.connections.intro"))),
      ),
      state.actionError || state.error ? errorBox(state.actionError ?? state.error) : null,
      h(
        "div",
        { class: "columns" },
        h("div", { class: "connection-list" }, state.connections.map(connectionCard)),
        h("aside", { class: "side" }, addForm()),
      ),
    );
  }

  function connectionCard(connection) {
    const isDemo = connection.kind === "demo";
    return h(
      "section",
      { class: "card connection" },
      h(
        "div",
        { class: "row-between" },
        h("h2", {}, connection.name),
        h("span", { class: `badge ${isDemo ? "demo" : "kind"}` }, t(`ui.connections.kinds.${connection.kind}`)),
      ),
      isDemo ? h("p", { class: "muted" }, t("ui.connections.demo_explained")) : claudeCodeDetails(connection),
      h(
        "div",
        { class: "actions" },
        h(
          "button",
          { type: "button", class: "secondary", disabled: state.tests[connection.id]?.running, onClick: () => test(connection.id) },
          state.tests[connection.id]?.running ? t("ui.connections.testing") : t("ui.connections.test"),
        ),
        isDemo ? null : h("button", { type: "button", class: "link", onClick: () => remove(connection) }, t("ui.connections.remove")),
        testResult(connection.id),
      ),
    );
  }

  function claudeCodeDetails(connection) {
    const model = MODELS.includes(connection.model)
      ? t(`ui.connections.models.${connection.model}`)
      : connection.model;
    return h(
      "div",
      { class: "connection-details" },
      h("p", {}, h("span", { class: "label" }, t("ui.connections.model_label")), " ", model),
      h(
        "p",
        {},
        h("span", { class: "label" }, t("ui.connections.folder_label")),
        " ",
        connection.config_dir ? h("code", {}, connection.config_dir) : t("ui.connections.folder_default"),
      ),
      accountLine(connection.id),
      h("p", { class: "small" }, t("ui.connections.login")),
      h(
        "div",
        { class: "command" },
        h("code", {}, connection.login_command),
        h(
          "button",
          { type: "button", class: "link", onClick: () => copy(connection) },
          state.copied === connection.id ? t("ui.connections.copied") : t("ui.connections.copy"),
        ),
      ),
      h("p", { class: "small muted" }, t("ui.connections.login_note")),
      h("p", { class: "small muted" }, t("ui.connections.read_only"), " ", t("ui.connections.cap")),
    );
  }

  function accountLine(id) {
    const account = state.accounts[id];
    if (!account || account.loading) return h("p", { class: "muted" }, t("ui.connections.checking"));
    if (account.error) return h("p", { class: "text-rebut" }, account.error.message);
    const data = account.data;
    if (!data?.logged_in) return h("p", { class: "text-qualify strong" }, t("ui.connections.not_logged_in"));
    return [
      h(
        "p",
        { class: "text-support strong" },
        t("ui.connections.account", { who: accountName(data) }),
        data.plan ? ` (${t("ui.connections.plan", { plan: data.plan })})` : "",
      ),
      data.outdated
        ? h("p", { class: "text-qualify" }, t("ui.connections.outdated", { version: data.version, minimum: data.minimum }))
        : null,
    ];
  }

  function testResult(id) {
    const test = state.tests[id];
    if (!test || test.running) return null;
    if (test.error) return h("span", { class: "text-rebut small test-result" }, test.error.message);
    return h("span", { class: "text-support small test-result" }, t("ui.connections.test_ok", { model: test.result.model }));
  }

  function addForm() {
    return h(
      "form",
      { class: "card side-card", onSubmit: add },
      h("h2", {}, t("ui.connections.add_title")),
      h("p", { class: "small muted" }, t("ui.connections.add_intro")),
      h(
        "label",
        { class: "field" },
        h("span", { class: "label" }, t("ui.connections.name")),
        h("input", {
          type: "text",
          required: true,
          value: form.name,
          placeholder: t("ui.connections.name_placeholder"),
          onInput: (event) => {
            form.name = event.target.value;
          },
        }),
      ),
      h(
        "label",
        { class: "field" },
        h("span", { class: "label" }, t("ui.connections.model")),
        h(
          "select",
          {
            onChange: (event) => {
              form.model = event.target.value;
            },
          },
          MODELS.map((m) => h("option", { value: m, selected: form.model === m }, t(`ui.connections.models.${m}`))),
        ),
      ),
      h(
        "label",
        { class: "field" },
        h("span", { class: "label" }, t("ui.connections.folder")),
        h("input", {
          type: "text",
          value: form.config_dir,
          placeholder: t("ui.connections.folder_placeholder"),
          onInput: (event) => {
            form.config_dir = event.target.value;
          },
        }),
        h("small", { class: "muted" }, t("ui.connections.folder_hint")),
      ),
      h("button", { type: "submit", class: "primary", disabled: state.busy }, t("ui.connections.add")),
    );
  }
}

/** "persona@ejemplo.org · Organización", or whichever of them is known. */
export function accountName(account) {
  return [account.email, account.organization].filter(Boolean).join(" · ");
}
