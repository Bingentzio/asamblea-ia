import os
import stat

import pytest

from asamblea.shortcut import create_shortcut

COMMAND = ["/opt/asamblea env/bin/asamblea"]


def test_linux_gets_a_launcher_in_the_menu_and_on_the_desktop(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DESKTOP_DIR", raising=False)
    (tmp_path / "Desktop").mkdir()
    written = create_shortcut(tmp_path, "linux", COMMAND)
    assert written == [
        tmp_path / ".local/share/applications/asamblea.desktop",
        tmp_path / "Desktop/asamblea.desktop",
    ]
    text = written[0].read_text(encoding="utf-8")
    # A path with a space is quoted; in a terminal, which stays open if the app cannot start.
    assert "Exec=sh -c \"'/opt/asamblea env/bin/asamblea' || { echo " in text
    assert "read -r _; }\"" in text and "Terminal=true" in text
    if os.name != "nt":  # Windows files have no "can run" bit
        assert written[1].stat().st_mode & stat.S_IXUSR
    # Again: the shortcut is replaced, not duplicated.
    assert create_shortcut(tmp_path, "linux", COMMAND) == written


def test_macos_and_windows_get_a_file_on_the_desktop(tmp_path):
    [mac] = create_shortcut(tmp_path, "darwin", COMMAND)
    assert mac.name == "Asamblea.command" and mac.read_text().startswith("#!/bin/sh")
    [win] = create_shortcut(tmp_path, "win32", COMMAND)
    assert win.name == "Asamblea.bat" and '"/opt/asamblea env/bin/asamblea"' in win.read_text()
    assert "if errorlevel 1 pause" in win.read_text() and "read -r _" in mac.read_text()


def test_a_file_that_is_not_ours_is_never_overwritten(tmp_path):
    (tmp_path / "Desktop").mkdir()
    (tmp_path / "Desktop" / "Asamblea.bat").write_text("mis cosas", encoding="utf-8")
    with pytest.raises(FileExistsError):
        create_shortcut(tmp_path, "win32", COMMAND)
    assert (tmp_path / "Desktop" / "Asamblea.bat").read_text(encoding="utf-8") == "mis cosas"


@pytest.mark.skipif(os.name == "nt", reason="the Linux launcher")
def test_the_desktop_folder_follows_xdg(tmp_path, monkeypatch):
    (tmp_path / "Escritorio").mkdir()
    monkeypatch.setenv("XDG_DESKTOP_DIR", str(tmp_path / "Escritorio"))
    written = create_shortcut(tmp_path, "linux", COMMAND)
    assert tmp_path / "Escritorio" / "asamblea.desktop" in written


def test_the_desktop_folder_is_read_from_user_dirs(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DESKTOP_DIR", raising=False)
    (tmp_path / "Escritorio").mkdir()
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config" / "user-dirs.dirs").write_text(
        '# comment\nXDG_DESKTOP_DIR="$HOME/Escritorio"\n', encoding="utf-8"
    )
    written = create_shortcut(tmp_path, "linux", COMMAND)
    assert tmp_path / "Escritorio" / "asamblea.desktop" in written
