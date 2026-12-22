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
