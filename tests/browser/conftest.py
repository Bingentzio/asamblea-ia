"""Browser tests: a real server and a headless browser, driven by Playwright.

They run with the rest when Playwright is installed (pip install -e ".[browser]"
and then: python -m playwright install chromium), and are skipped otherwise.
"""

import socket
import threading
import time

import pytest

pytest.importorskip("playwright")

import uvicorn  # noqa: E402

from asamblea.config import Settings  # noqa: E402
from asamblea.engine.db import connect  # noqa: E402
from asamblea.web.app import SHUTDOWN_GRACE_SECONDS, create_app  # noqa: E402

# Fast enough for tests, slow enough to see the review "in progress".
DEMO_DELAY = 0.05


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LiveServer:
    def __init__(self, data_dir):
        self.settings = Settings(data_dir=data_dir, port=free_port(), demo_delay=DEMO_DELAY)
        self.url = f"http://127.0.0.1:{self.settings.port}"
        config = uvicorn.Config(
            create_app(self.settings),
            host="127.0.0.1",
            port=self.settings.port,
            log_level="warning",
            timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS,
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("The test server did not start")
            time.sleep(0.02)
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(10)
        assert not self.thread.is_alive(), "The server did not stop"

    def db(self):
        """A direct connection, to set up situations the page cannot create."""
        return connect(self.settings.db_path)


@pytest.fixture
def server(tmp_path):
    with LiveServer(tmp_path / "data") as live:
        yield live


@pytest.fixture
def app_page(page, server):
    """A page on the app that fails the test on any JavaScript error."""
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # The browser also logs every API answer with an error status; the page handles those.
    page.on(
        "console",
        lambda msg: errors.append(msg.text)
        if msg.type == "error" and not msg.text.startswith("Failed to load resource")
        else None,
    )
    page.set_default_timeout(10_000)
    page.goto(server.url)
    yield page
    page.close()  # Ends the live view, so the server can stop at once.
    assert errors == []
