from asamblea.cli import main, parse_args


def test_defaults_listen_on_loopback():
    settings = parse_args([])
    assert settings.host == "127.0.0.1" and settings.is_loopback


def test_network_host_is_refused(capsys):
    assert main(["--host", "0.0.0.0"]) == 2
    assert "ssh -L" in capsys.readouterr().err
