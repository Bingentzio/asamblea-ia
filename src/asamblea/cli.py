"""Command line.

* ``asamblea`` (or ``asamblea serve``) starts the local server with safe defaults
  and opens the app in the browser once it is ready (``--no-browser`` to skip it).
* ``asamblea demo`` runs a whole review with the demo connection, in memory, and
  prints the minutes. Nothing is saved.
* ``asamblea backup [file or folder]`` copies all the app's data, without keys.
* ``asamblea restore <file>`` puts a backup back; the app must be closed.
* ``asamblea shortcut`` puts a shortcut on the desktop that starts the app.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import threading
import time
import webbrowser
from pathlib import Path

from asamblea.config import DEFAULT_HOST, DEFAULT_PORT, Settings, default_data_dir
from asamblea.data_lock import DataFolderInUse, lock_data_folder
from asamblea.engine.errors import UserError
from asamblea.texts import text

DEMO_DELAY_SECONDS = 0.8
BROWSER_WAIT_SECONDS = 15
DEMO_SPEAKERS = ["senior-developer", "security", "support", "future-maintainer", "devils-advocate"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="asamblea", description=text("app.tagline"))
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--no-browser", action="store_true", help=text("cli.no_browser_help"))
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help=text("cli.serve_help"))
    demo = commands.add_parser("demo", help=text("cli.demo_help"))
    demo.add_argument("--folder", type=Path, default=None, help=text("cli.demo_folder_help"))
    demo.add_argument("--question", default=text("cli.demo_question"))
    demo.add_argument("--rounds", type=int, default=2)
    demo.add_argument("--speakers", nargs="+", default=DEMO_SPEAKERS)
    backup = commands.add_parser("backup", help=text("cli.backup_help"))
    backup.add_argument(
        "target", type=Path, nargs="?", default=Path.cwd(), help=text("cli.backup_target_help")
    )
    restore = commands.add_parser("restore", help=text("cli.restore_help"))
    restore.add_argument("source", type=Path)
    commands.add_parser("shortcut", help=text("cli.shortcut_help"))
    return parser


def parse_args(argv: list[str] | None = None) -> tuple[argparse.Namespace, Settings]:
    args = _parser().parse_args(argv)
    settings = Settings(
        data_dir=args.data_dir or default_data_dir(),
        host=args.host,
        port=args.port,
        demo_delay=DEMO_DELAY_SECONDS,
    )
    return args, settings


def serve(settings: Settings, open_browser: bool = True) -> int:
    if not settings.is_loopback:
        # Opening to the network needs a password and HTTPS, which do not exist yet.
        print(text("cli.network_refused", port=settings.port), file=sys.stderr)
        return 2

    host = f"[{settings.host}]" if ":" in settings.host else settings.host  # IPv6
    url = f"http://{host}:{settings.port}"
    try:
        lock = lock_data_folder(settings.data_dir)
    except DataFolderInUse:
        # Started again (a second click on the shortcut): open the one that is running.
        if open_browser and _answers(url):
            print(text("cli.already_open", url=url), flush=True)
            webbrowser.open(url)
            return 0
        print(text("cli.data_dir_in_use", path=settings.data_dir), file=sys.stderr)
        return 2

    if _port_taken(settings.host, settings.port):
        # Said here, in words: from a shortcut there may be nobody reading a traceback.
        lock.close()
        print(text("cli.port_in_use", port=settings.port), file=sys.stderr)
        return 2

    from asamblea.engine.db import written_by_newer_version

    if written_by_newer_version(settings.db_path):
        lock.close()
        print(text("cli.database_is_newer", path=settings.db_path), file=sys.stderr)
        return 2

    import uvicorn

    from asamblea.web.app import SHUTDOWN_GRACE_SECONDS, create_app

    print(text("cli.starting", url=url), flush=True)
    print(text("cli.data_dir", path=settings.data_dir), flush=True)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host=settings.host,
            port=settings.port,
            log_level="warning",
            timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS,
        )
    )
    if open_browser:
        threading.Thread(target=open_when_ready, args=(server, url), daemon=True).start()
    try:
        server.run()
    finally:
        lock.close()
    return 0


def _port_taken(host: str, port: int) -> bool:
    """Whether another program already listens where the app would."""
    import socket

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def _answers(url: str) -> bool:
    """Whether the app answers at this address (only on this computer)."""
    import urllib.request

    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def shortcut() -> int:
    from asamblea.shortcut import create_shortcut

    try:
        written = create_shortcut()
    except FileExistsError as error:
        print(text("cli.shortcut_exists", path=error.args[0]), file=sys.stderr)
        return 2
    for path in written:
        print(text("cli.shortcut_done", path=path))
    return 0


def open_when_ready(server, url: str, timeout: float = BROWSER_WAIT_SECONDS) -> bool:
    """Open the app in the browser once the server answers. Opening it earlier would
    show an error page. False if the server never got ready (it failed to start)."""
    deadline = time.monotonic() + timeout
    while not server.started:
        if server.should_exit or time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    webbrowser.open(url)
    return True


def demo(args: argparse.Namespace) -> int:
    from asamblea.engine.bootstrap import sample_project_folder
    from asamblea.engine.demo_review import run_demo_review

    folder = args.folder or sample_project_folder()
    try:
        print(run_demo_review(folder, args.question, args.speakers, args.rounds))
    except (UserError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


def backup(args: argparse.Namespace, settings: Settings) -> int:
    from asamblea.engine.backup import make_backup

    if not settings.db_path.exists():
        print(text("cli.nothing_to_back_up", path=settings.data_dir), file=sys.stderr)
        return 2
    try:
        target = make_backup(settings.db_path, args.target)
    except FileExistsError as error:
        print(text("cli.backup_exists", path=error.args[0]), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 2
    print(text("cli.backup_done", path=target))
    return 0


def restore(args: argparse.Namespace, settings: Settings) -> int:
    from asamblea.engine.backup import NewerBackup, NotABackup, restore_backup

    try:
        lock = lock_data_folder(settings.data_dir)
    except DataFolderInUse:
        print(text("cli.restore_app_open", path=settings.data_dir), file=sys.stderr)
        return 2
    try:
        kept = restore_backup(settings.db_path, args.source)
    except NotABackup:
        print(text("cli.not_a_backup", path=args.source), file=sys.stderr)
        return 2
    except NewerBackup:
        print(text("cli.backup_is_newer", path=args.source), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)  # permissions, a full disk: the real cause, as it is
        return 2
    finally:
        lock.close()
    print(text("cli.restore_done", path=args.source))
    if kept:
        print(text("cli.restore_kept", path=kept))
    return 0


def main(argv: list[str] | None = None) -> int:
    args, settings = parse_args(argv)
    if args.command == "demo":
        return demo(args)
    if args.command == "backup":
        return backup(args, settings)
    if args.command == "restore":
        return restore(args, settings)
    if args.command == "shortcut":
        return shortcut()
    return serve(settings, open_browser=not args.no_browser)
