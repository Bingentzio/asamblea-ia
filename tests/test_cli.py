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
