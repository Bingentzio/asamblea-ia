"""Command line: ``asamblea`` starts the local server with safe defaults."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from asamblea.config import DEFAULT_HOST, DEFAULT_PORT, Settings, default_data_dir
from asamblea.texts import text


def parse_args(argv: list[str] | None = None) -> Settings:
    parser = argparse.ArgumentParser(prog="asamblea", description=text("app.tagline"))
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    return Settings(data_dir=args.data_dir or default_data_dir(), host=args.host, port=args.port)


def main(argv: list[str] | None = None) -> int:
    settings = parse_args(argv)
    if not settings.is_loopback:
        # Opening to the network needs a password and HTTPS, which do not exist yet.
        print(text("cli.network_refused", port=settings.port), file=sys.stderr)
        return 2

    import uvicorn

    from asamblea.web.app import create_app

    print(text("cli.starting", host=settings.host, port=settings.port))
    print(text("cli.data_dir", path=settings.data_dir))
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")
    return 0
