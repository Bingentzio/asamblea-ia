"""Command line.

* ``asamblea`` (or ``asamblea serve``) starts the local server with safe defaults.
* ``asamblea demo`` runs a whole review with the demo connection, in memory, and
  prints the minutes. Nothing is saved.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from asamblea.config import DEFAULT_HOST, DEFAULT_PORT, Settings, default_data_dir
from asamblea.data_lock import DataFolderInUse, lock_data_folder
from asamblea.texts import text

DEMO_DELAY_SECONDS = 0.8
DEMO_SPEAKERS = ["senior-developer", "security", "support", "future-maintainer", "devils-advocate"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="asamblea", description=text("app.tagline"))
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data-dir", type=Path, default=None)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help=text("cli.serve_help"))
    demo = commands.add_parser("demo", help=text("cli.demo_help"))
    demo.add_argument("--folder", type=Path, default=None, help=text("cli.demo_folder_help"))
    demo.add_argument("--question", default=text("cli.demo_question"))
    demo.add_argument("--rounds", type=int, default=2)
    demo.add_argument("--speakers", nargs="+", default=DEMO_SPEAKERS)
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


def serve(settings: Settings) -> int:
    if not settings.is_loopback:
        # Opening to the network needs a password and HTTPS, which do not exist yet.
        print(text("cli.network_refused", port=settings.port), file=sys.stderr)
        return 2

    try:
        lock = lock_data_folder(settings.data_dir)
    except DataFolderInUse:
        print(text("cli.data_dir_in_use", path=settings.data_dir), file=sys.stderr)
        return 2

    import uvicorn

    from asamblea.web.app import SHUTDOWN_GRACE_SECONDS, create_app

    print(text("cli.starting", host=settings.host, port=settings.port), flush=True)
    print(text("cli.data_dir", path=settings.data_dir), flush=True)
    try:
        uvicorn.run(
            create_app(settings),
            host=settings.host,
            port=settings.port,
            log_level="warning",
            timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS,
        )
    finally:
        lock.close()
    return 0


def demo(args: argparse.Namespace) -> int:
    from asamblea.engine.bootstrap import sample_project_folder
    from asamblea.engine.demo_review import run_demo_review

    folder = args.folder or sample_project_folder()
    print(run_demo_review(folder, args.question, args.speakers, args.rounds))
    return 0


def main(argv: list[str] | None = None) -> int:
    args, settings = parse_args(argv)
    if args.command == "demo":
        return demo(args)
    return serve(settings)
