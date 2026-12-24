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


def _data_folder(tmp_path):
    """A data folder with a migrated database and one project."""
    from asamblea.engine.db import connect, migrate
    from asamblea.engine.workspaces import create_project, ensure_workspace

    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "asamblea.db")
    migrate(conn)
    create_project(conn, ensure_workspace(conn, "Personal").id, "Copiado")
    conn.commit()
    conn.close()
    return folder


def _projects(folder):
    import sqlite3

    conn = sqlite3.connect(folder / "asamblea.db")
    try:
        return [r[0] for r in conn.execute("SELECT name FROM project")]
    finally:
        conn.close()


def test_a_backup_restores_everything_and_keeps_what_it_replaced(tmp_path, capsys):
    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0
    assert "sin claves" not in capsys.readouterr().err

    # Later the data changes; restoring brings back the copy.
    import sqlite3

    conn = sqlite3.connect(folder / "asamblea.db")
    conn.execute("UPDATE project SET name = 'Cambiado'")
    conn.commit()
    conn.close()
    assert main(["--data-dir", str(folder), "restore", str(copy)]) == 0
    assert _projects(folder) == ["Copiado"]
    kept = [p for p in folder.iterdir() if "antes-de-restaurar" in p.name]
    assert len(kept) == 1 and _projects_in(kept[0]) == ["Cambiado"]


def _projects_in(path):
    import sqlite3

    conn = sqlite3.connect(path)
    try:
        return [r[0] for r in conn.execute("SELECT name FROM project")]
    finally:
        conn.close()


def test_a_backup_never_overwrites_a_file_and_restore_refuses_other_files(tmp_path, capsys):
    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    copy.write_text("algo")
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 2
    assert main(["--data-dir", str(folder), "restore", str(copy)]) == 2
    assert "no es una copia" in capsys.readouterr().err
    assert _projects(folder) == ["Copiado"]


def test_restore_waits_for_the_app_to_be_closed(tmp_path, capsys):
    from asamblea.data_lock import lock_data_folder

    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0
    lock = lock_data_folder(folder)
    try:
        assert main(["--data-dir", str(folder), "restore", str(copy)]) == 2
    finally:
        lock.close()
    assert "Ciérrala" in capsys.readouterr().err


def test_starting_again_opens_the_app_that_is_already_running(tmp_path, monkeypatch, capsys):
    from asamblea import cli
    from asamblea.data_lock import lock_data_folder

    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli, "_answers", lambda url: True)
    first = lock_data_folder(tmp_path)
    try:
        assert main(["--data-dir", str(tmp_path)]) == 0
        assert len(opened) == 1 and opened[0].startswith("http://127.0.0.1:")
        # Without a browser to open, or nobody answering, it is the old message.
        monkeypatch.setattr(cli, "_answers", lambda url: False)
        assert main(["--data-dir", str(tmp_path)]) == 2
    finally:
        first.close()


def test_the_shortcut_command(tmp_path, monkeypatch, capsys):
    from asamblea import shortcut

    monkeypatch.setattr(shortcut.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_DESKTOP_DIR", raising=False)
    assert main(["shortcut"]) == 0
    assert "Acceso directo creado" in capsys.readouterr().out


def test_a_backup_works_from_a_folder_with_a_question_mark_and_leaves_no_half_copy(tmp_path):
    import sqlite3

    import pytest

    from asamblea.engine.backup import make_backup

    folder = tmp_path / "datos ¿de quién? #1"
    folder.mkdir()
    source = folder / "asamblea.db"
    sqlite3.connect(source).execute("CREATE TABLE t (x)").connection.close()
    copy = make_backup(source, tmp_path / "copia.db")
    assert sqlite3.connect(copy).execute("SELECT name FROM sqlite_master").fetchone()[0] == "t"
    broken = folder / "broken.db"
    broken.write_text("this is not a database, however long it is" * 40)
    with pytest.raises(sqlite3.DatabaseError):
        make_backup(broken, tmp_path / "otra.db")
    assert not (tmp_path / "otra.db").exists()


def test_the_demo_command_says_what_is_wrong_instead_of_failing(capsys):
    from asamblea.cli import main

    assert main(["demo", "--speakers", "40"]) == 2
    assert capsys.readouterr().err.strip()


def test_a_backup_and_the_database_are_readable_by_their_owner_only(tmp_path):
    import os

    if os.name == "nt":
        return
    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0
    assert copy.stat().st_mode & 0o077 == 0
    assert (folder / "asamblea.db").stat().st_mode & 0o077 == 0


def test_restore_works_when_the_current_database_is_damaged(tmp_path, capsys):
    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0
    database = folder / "asamblea.db"
    database.write_bytes(b"this is not a database any more" * 50)
    (folder / "asamblea.db-wal").write_bytes(b"stale")

    assert main(["--data-dir", str(folder), "restore", str(copy)]) == 0
    assert _projects(folder) == ["Copiado"]
    kept = sorted(p.name for p in folder.iterdir() if "antes-de-restaurar" in p.name)
    assert kept[-1].endswith("-wal")  # set aside untouched, with its write-ahead file
    assert not (folder / "asamblea.db-wal").exists() or (folder / "asamblea.db-wal").read_bytes() != b"stale"
    assert (folder / kept[0]).read_bytes().startswith(b"this is not a database")


def test_restore_says_the_real_cause_when_it_is_not_the_backup(tmp_path, capsys, monkeypatch):
    from asamblea.engine import backup

    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0

    def no_room(*_):
        raise OSError("No space left on device")

    monkeypatch.setattr(backup, "create_private", no_room)
    assert main(["--data-dir", str(folder), "restore", str(copy)]) == 2
    err = capsys.readouterr().err
    assert "No space left" in err and "no es una copia" not in err


def test_a_taken_port_is_said_in_words(tmp_path, capsys):
    import socket

    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        code = main(
            ["--data-dir", str(tmp_path / "data"), "--port", str(port), "--no-browser", "serve"]
        )
    assert code == 2
    assert f"El puerto {port} ya lo usa otro programa" in capsys.readouterr().err


def _from_the_future(path):
    import sqlite3

    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO schema_migration VALUES (9999, 'from_the_future', 'x', '2030-01-01')")
    conn.commit()
    conn.close()


def test_a_backup_from_a_newer_version_is_refused(tmp_path, capsys):
    folder = _data_folder(tmp_path)
    copy = tmp_path / "copia.db"
    assert main(["--data-dir", str(folder), "backup", str(copy)]) == 0
    _from_the_future(copy)
    capsys.readouterr()

    assert main(["--data-dir", str(folder), "restore", str(copy)]) == 2
    assert "más nueva" in capsys.readouterr().err
    assert not [p for p in folder.iterdir() if "antes-de-restaurar" in p.name]  # nothing was touched


def test_data_from_a_newer_version_is_not_opened(tmp_path, capsys):
    folder = _data_folder(tmp_path)
    _from_the_future(folder / "asamblea.db")
    assert main(["--data-dir", str(folder), "--port", "0", "--no-browser", "serve"]) == 2
    assert "más nueva" in capsys.readouterr().err
