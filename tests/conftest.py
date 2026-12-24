import json
import os
import stat
import sys
import textwrap

import pytest
from fastapi.testclient import TestClient

from asamblea.config import Settings
from asamblea.engine import reviews, workspaces
from asamblea.engine.bootstrap import open_database
from asamblea.engine.connections import CompletionResult, list_connections
from asamblea.engine.connections.base import ProviderError
from asamblea.web.app import create_app


@pytest.fixture
def db(tmp_path):
    """A fresh database with migrations, fixed tags and built-in profiles loaded."""
    conn, _ = open_database(tmp_path / "test.db")
    yield conn
    conn.close()


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


# --- helpers for review tests ---------------------------------------------------------

APP_CODE = """\
import time

MAX_RETRIES = 5


def send(message):
    for attempt in range(MAX_RETRIES):
        time.sleep(2 ** attempt)
    return False
"""

DECISIONS_DOC = """\
# Decisiones

## Reintentos

Se reintenta cinco veces con espera exponencial.

## Datos

Solo se guarda el correo.
"""


@pytest.fixture
def project_folder(tmp_path):
    folder = tmp_path / "code"
    folder.mkdir()
    (folder / "app.py").write_text(APP_CODE, encoding="utf-8")
    (folder / "DECISIONS.md").write_text(DECISIONS_DOC, encoding="utf-8")
    return folder


@pytest.fixture
def project(db, project_folder):
    workspace = workspaces.list_workspaces(db)[0]
    demo = list_connections(db, workspace.id)[0]
    return workspaces.create_project(
        db, workspace.id, "Pruebas", folders=[project_folder], default_connection_id=demo.id
    )


@pytest.fixture
def convene(db, project):
    """Convene a review with sensible defaults; keyword arguments override them."""

    def _convene(**overrides):
        fields = {
            "project_id": project.id,
            "question": "¿Están bien los reintentos?",
            "review_type": "code_review",
            "agenda": [reviews.AgendaItemInput(title="Reintentos")],
            "speaker_ids": ["senior-developer", "security", "qa"],
            "connection_id": project.default_connection_id,
            "rounds": 2,
            "pause_between_rounds": False,
            # Scripted speakers agree on everything, which would skip rounds: tests of the
            # rounds keep them all, and those of the early close ask for it.
            "close_early": False,
            # Most tests are about the debate with initial reports; those of the deep
            # reading ask for it.
            "deep_reading": False,
        }
        fields.update(overrides)
        return reviews.convene(db, reviews.ConveneRequest(**fields))

    return _convene


class ScriptedProvider:
    """Answers each call from a script, so a test can build exact situations.

    ``overrides`` maps (task, speaker_id, round) to fields merged into every item
    of that answer; under ``"_top"``, fields of the answer itself (``findings``,
    ``new_findings``). Round is 0 for initial reports and None for the proposal and
    the minutes.
    """

    kind = "scripted"

    def __init__(self, overrides=None, fail_at_call=None):
        self.overrides = overrides or {}
        self.fail_at_call = fail_at_call
        self.requests = []

    def complete(self, request):
        self.requests.append(request)
        if self.fail_at_call is not None and len(self.requests) == self.fail_at_call:
            raise ProviderError("usage limit reached")
        review = request.review
        key = (request.task, request.speaker_id, request.round)
        extra = dict(self.overrides.get(key, {}))
        top = extra.pop("_top", {})
        items = [item.position for item in review.items]
        if request.task == "initial_report":
            body = {"items": [{"item": i, "stance": "support", "reason": "ok",
                               "evidence": [{"basis": "assumption"}], **extra} for i in items]}
        elif request.task == "proposal":
            body = {"items": [{"item": i, "text": "Reintentar cinco veces con espera",
                               **extra} for i in items]}
        elif request.task == "statement":
            item = {"item": None, "stance": "support", "reason": "de acuerdo"}
            if request.round == review.final_round:
                item["vote"] = {"vote": "for", "reason": "bien"}
            body = {"items": [{**item, "item": i, **extra} for i in items]}
        elif request.task == "findings":
            body = {"findings": []}
        elif request.task == "deep_reading":
            body = {"summary": "Lectura", "plan": [{"step": "Arreglar los reintentos", "effort": "2 horas"}],
                    "findings": [{"item": items[0], "text": "No hay espera entre reintentos"}],
                    "items": [{"item": i, "verdict": "Se sostiene con cambios",
                               "proposal": "Reintentar cinco veces con espera", **extra} for i in items]}
        else:
            body = {"summary": "Resumen", "items": [], **extra}
        body.update(top)
        return CompletionResult(text=json.dumps(body), model="scripted")


@pytest.fixture
def scripted():
    return ScriptedProvider


# --- a fake Claude Code -------------------------------------------------------------

FAKE = textwrap.dedent(
    """\
    import json, os, sys
    from pathlib import Path

    log = Path(os.environ["FAKE_LOG"])
    mode = os.environ.get("FAKE_MODE", "ok")
    args = sys.argv[1:]
    if args == ["--version"]:
        print(os.environ.get("FAKE_VERSION", "2.1.355") + " (Claude Code)")
        sys.exit(0)
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": mode != "logged_out", "email": "ane@example.org",
                          "orgName": "Personal", "authMethod": "claude.ai",
                          "subscriptionType": "pro"}))
        sys.exit(0)
    files = sorted(str(p.relative_to(Path.cwd())) for p in Path.cwd().rglob("*") if p.is_file())
    system = Path(args[args.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
    settings = json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))
    record = {"args": args, "cwd": os.getcwd(), "files": files, "stdin": sys.stdin.read(),
              "system": system, "settings": settings,
              "env": {k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                                      "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR")}}
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps(record) + "\\n")
    if mode == "limit":
        print(json.dumps({"type": "result", "is_error": True,
                          "result": "Claude usage limit reached. Your limit will reset at 5pm."}))
        sys.exit(1)
    if mode == "crash":
        print("organization policy forbids this account", file=sys.stderr)
        sys.exit(2)
    answer = os.environ.get("FAKE_ANSWER", '{"ok": true}')
    print(json.dumps({"type": "result", "is_error": False, "result": answer,
                      "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100,
                                "cache_read_input_tokens": 1000, "output_tokens": 50},
                      "modelUsage": {"claude-test-1": {}}}))
    """
)


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """A fake ``claude``, also first in PATH; what it got is in ``calls()``.

    ``FAKE_MODE`` changes what it answers: ok, limit, crash or logged_out.
    Nothing in the tests runs the real program or uses an account.
    """
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE, encoding="utf-8")
    if os.name == "nt":
        program = tmp_path / "claude.cmd"
        program.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        program = tmp_path / "claude"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        program.chmod(program.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")

    class Fake:
        path = str(program)

        @staticmethod
        def calls():
            if not log.exists():
                return []
            return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    return Fake
