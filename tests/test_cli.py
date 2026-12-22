import pytest

from asamblea.cli import main, parse_args


def test_defaults_listen_on_loopback():
    _, settings = parse_args([])
    assert settings.host == "127.0.0.1" and settings.is_loopback


def test_network_host_is_refused(capsys):
    assert main(["--host", "0.0.0.0"]) == 2
    assert "ssh -L" in capsys.readouterr().err


def test_demo_command_prints_minutes(capsys):
    assert main(["demo", "--rounds", "1", "--speakers", "qa", "security", "support"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# Acta:") and "conexión demo" in out


def test_only_one_server_per_data_folder(tmp_path):
    from asamblea.data_lock import DataFolderInUse, lock_data_folder

    first = lock_data_folder(tmp_path)
    try:
        with pytest.raises(DataFolderInUse):
            lock_data_folder(tmp_path)
    finally:
        first.close()
    lock_data_folder(tmp_path).close()  # Free again once the first one ends.


class FakeServer:
    def __init__(self, started=False, should_exit=False):
        self.started = started
        self.should_exit = should_exit


def test_browser_opens_only_when_the_server_is_ready(monkeypatch):
    import threading

    from asamblea import cli

    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    server = FakeServer()
    threading.Timer(0.2, lambda: setattr(server, "started", True)).start()
    assert cli.open_when_ready(server, "http://127.0.0.1:8000") is True
    assert opened == ["http://127.0.0.1:8000"]


def test_browser_does_not_open_if_the_server_fails(monkeypatch):
    from asamblea import cli

    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    assert cli.open_when_ready(FakeServer(should_exit=True), "http://x") is False
    assert cli.open_when_ready(FakeServer(), "http://x", timeout=0.1) is False
    assert opened == []


def test_no_browser_option():
    from asamblea.cli import parse_args

    assert parse_args([])[0].no_browser is False
    assert parse_args(["--no-browser", "serve"])[0].no_browser is True
