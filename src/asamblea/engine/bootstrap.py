"""Start-up: migrate the database and load the fixed catalogue."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from asamblea.engine.connections import ensure_demo_connection, list_connections
from asamblea.engine.db import connect, migrate, transaction
from asamblea.engine.profiles import load_builtin_profiles, sync_builtin_profiles
from asamblea.engine.tags import load_fixed_tags, sync_fixed_tags
from asamblea.engine.workspaces import create_project, ensure_workspace, list_workspaces
from asamblea.texts import text

DEFAULT_WORKSPACE = "Personal"


def sample_project_folder() -> Path:
    """Folder of the invented sample project shipped with the app."""
    return Path(str(resources.files("asamblea.catalog") / "sample_project"))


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
    sample = sample_project_folder()
    # With no project at all (first start, or one cut short before creating it), an
    # invented sample project, so the first screen is never empty.
    if conn.execute("SELECT COUNT(*) FROM project").fetchone()[0] == 0:
        workspace = list_workspaces(conn)[0]
        demo = next((c for c in list_connections(conn, workspace.id) if c.kind == "demo"), None)
        create_project(
            conn,
            workspace.id,
            text("sample_project.name"),
            context=text("sample_project.context"),
            # Without its folder (a broken install) it is still created, just empty.
            folders=[sample] if sample.is_dir() else [],
            default_connection_id=demo.id if demo else None,
        )
    repoint_sample_folder(conn, sample)
    return StartupReport(applied, len(tags), len(profiles))


def repoint_sample_folder(conn: sqlite3.Connection, sample: Path) -> None:
    """The sample folder lives inside the installed app, so its path changes when the app
    is reinstalled elsewhere. Point projects that use an old copy to the current one."""
    if not sample.is_dir():
        return
    stale = [
        r["path"]
        for r in conn.execute("SELECT DISTINCT path FROM project_folder")
        if Path(r["path"]).parts[-3:] == sample.parts[-3:]
        and Path(r["path"]) != sample
        and not Path(r["path"]).is_dir()
    ]
    if stale:
        with transaction(conn):
            conn.executemany(
                "UPDATE OR IGNORE project_folder SET path = ? WHERE path = ?",
                [(str(sample), path) for path in stale],
            )


def open_database(path: Path | str) -> tuple[sqlite3.Connection, StartupReport]:
    conn = connect(path)
    return conn, initialise(conn)
