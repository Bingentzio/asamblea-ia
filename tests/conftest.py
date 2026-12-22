import pytest
from fastapi.testclient import TestClient

from asamblea.config import Settings
from asamblea.engine.bootstrap import open_database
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
