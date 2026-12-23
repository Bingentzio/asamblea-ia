"""A shortcut on the desktop that starts the app and opens it in the browser.

Written as plain files, without extra packages: a ``.desktop`` launcher on Linux, a
``.command`` script on macOS and a ``.bat`` file on Windows. Starting it again while the
app is open only opens the browser (see ``cli.serve``).
"""

from __future__ import annotations

import os
import shlex
import shutil
import stat
import sys
from pathlib import Path


def launch_command() -> list[str]:
    """How to start the app from outside a terminal: the installed command if there is one."""
    found = shutil.which("asamblea")
    return [found] if found else [sys.executable, "-m", "asamblea"]


def _desktop(home: Path) -> Path:
    """The desktop folder: it has another name in other languages (~/Escritorio). Read
    from the environment or from ~/.config/user-dirs.dirs, as the desktop does; else ~/Desktop."""
    configured = os.environ.get("XDG_DESKTOP_DIR")
    if not configured:
        dirs = home / ".config" / "user-dirs.dirs"
        try:
            for line in dirs.read_text(encoding="utf-8").splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "XDG_DESKTOP_DIR":
                    configured = value.strip().strip('"').replace("$HOME", str(home))
        except OSError:
            pass
    return Path(configured).expanduser() if configured else home / "Desktop"


def create_shortcut(
    home: Path | None = None, platform: str | None = None, command: list[str] | None = None
) -> list[Path]:
    """Write the shortcut and return the files written. Never overwrites a file that is
    not one of ours: an existing shortcut of the app is replaced, so it stays up to date."""
    home = home or Path.home()
    platform = platform or sys.platform
    command = command or launch_command()
    written: list[Path] = []
    if platform.startswith("linux") or platform.startswith("freebsd"):
        content = "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Name=Asamblea",
                "Comment=Prepara una decisión con una asamblea de participantes",
                f"Exec={shlex.join(command)}",
                "Icon=applications-office",
                "Terminal=false",
                "Categories=Office;Development;",
                "",
            ]
        )
        targets = [home / ".local" / "share" / "applications" / "asamblea.desktop"]
        if _desktop(home).is_dir():
            targets.append(_desktop(home) / "asamblea.desktop")
        for target in targets:
            written.append(_write(target, content, executable=True))
    elif platform == "darwin":
        content = f"#!/bin/sh\n# Asamblea: abre la app en el navegador.\nexec {shlex.join(command)}\n"
        written.append(_write(home / "Desktop" / "Asamblea.command", content, executable=True))
    elif platform.startswith("win"):
        quoted = " ".join(f'"{part}"' for part in command)
        content = f"@echo off\r\nrem Asamblea: abre la app en el navegador.\r\n{quoted}\r\n"
        written.append(_write(home / "Desktop" / "Asamblea.bat", content, executable=False))
    else:
        raise OSError(f"Unknown system: {platform}")
    return written


MARK = "Asamblea"


def _write(target: Path, content: str, executable: bool) -> Path:
    if target.exists() and MARK not in target.read_text(encoding="utf-8", errors="replace"):
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    if executable:
        target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target
