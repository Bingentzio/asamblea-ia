import json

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
        }
        fields.update(overrides)
        return reviews.convene(db, reviews.ConveneRequest(**fields))

    return _convene


class ScriptedProvider:
    """Answers each call from a script, so a test can build exact situations.

    ``overrides`` maps (task, speaker_id, round) to fields merged into every item
    of that answer. Round is 0 for initial reports and None for the proposal and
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
        extra = self.overrides.get(key, {})
        items = [item.id for item in review.items]
        if request.task == "initial_report":
            body = {"items": [{"agenda_item_id": i, "stance": "support", "reason": "ok",
                               "evidence": [{"basis": "assumption"}], **extra} for i in items]}
        elif request.task == "proposal":
            body = {"items": [{"agenda_item_id": i, "text": "Reintentar cinco veces con espera",
                               **extra} for i in items]}
        elif request.task == "statement":
            item = {"agenda_item_id": None, "stance": "support", "reason": "de acuerdo"}
            if request.round == review.final_round:
                item["vote"] = {"vote": "for", "reason": "bien"}
            body = {"items": [{**item, "agenda_item_id": i, **extra} for i in items]}
        else:
            body = {"summary": "Resumen", "items": [], **extra}
        return CompletionResult(text=json.dumps(body), model="scripted")


@pytest.fixture
def scripted():
    return ScriptedProvider
