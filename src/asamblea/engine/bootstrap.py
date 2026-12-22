"""Start-up: migrate the database and load the fixed catalogue."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from asamblea.engine.connections import ensure_demo_connection
from asamblea.engine.db import connect, migrate, transaction
from asamblea.engine.profiles import load_builtin_profiles, sync_builtin_profiles
from asamblea.engine.tags import load_fixed_tags, sync_fixed_tags
from asamblea.engine.workspaces import ensure_workspace

DEFAULT_WORKSPACE = "Personal"


@dataclass(frozen=True)
class StartupReport:
    migrations_applied: list[str]
    fixed_tags: int
    builtin_profiles: int


def initialise(conn: sqlite3.Connection) -> StartupReport:
    applied = migrate(conn)
    tags = load_fixed_tags()
    with transaction(conn):
        sync_fixed_tags(conn, tags)
    profiles = load_builtin_profiles()
    sync_builtin_profiles(conn, profiles)
    with transaction(conn):
        # A first start gets one workspace with the demo connection ready to use.
        if conn.execute("SELECT COUNT(*) FROM workspace").fetchone()[0] == 0:
            workspace = ensure_workspace(conn, DEFAULT_WORKSPACE)
            ensure_demo_connection(conn, workspace.id)
    return StartupReport(applied, len(tags), len(profiles))


def open_database(path: Path | str) -> tuple[sqlite3.Connection, StartupReport]:
    conn = connect(path)
    return conn, initialise(conn)
