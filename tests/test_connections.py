import pytest

from asamblea.engine import connections, workspaces
from asamblea.engine.connections import CompletionRequest, ConnectionNotAvailable
from asamblea.engine.connections.demo import DemoProvider


def test_demo_connection_exists_on_first_start(db):
    workspace = workspaces.list_workspaces(db)[0]
    [demo] = connections.list_connections(db, workspace.id)
    assert demo.kind == "demo" and demo.credential_ref is None


def test_demo_answers_are_marked_free_and_deterministic():
    provider = DemoProvider()
    request = CompletionRequest(task="statement", system="s", prompt="p", speaker_id="qa")
    first = provider.complete(request)
    assert first.is_demo and first.cost is None and first.text.startswith("[Demo]")
    assert provider.complete(request) == first


def test_unknown_task_falls_back_to_default():
    result = DemoProvider().complete(CompletionRequest(task="whatever", system="", prompt=""))
    assert result.is_demo


def test_kinds_not_built_yet_say_so():
    connection = connections.Connection(id=1, workspace_id=1, name="x", kind="claude_api", model="m")
    with pytest.raises(ConnectionNotAvailable):
        connections.provider_for(connection)
