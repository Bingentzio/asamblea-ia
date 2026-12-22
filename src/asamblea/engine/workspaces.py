"""Workspaces and projects.

A workspace (for example Personal or Work) fully separates connections,
libraries, projects and history. A project belongs to one workspace.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from pydantic import BaseModel

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.profiles import PACKS


class Workspace(BaseModel):
    id: int
    name: str


class Project(BaseModel):
    id: int
    workspace_id: int
    name: str
    context: str = ""
    default_connection_id: int | None = None
    packs: list[str] = []


def ensure_workspace(conn: sqlite3.Connection, name: str) -> Workspace:
    conn.execute(
        "INSERT INTO workspace (name, created_at) VALUES (?, ?) ON CONFLICT (name) DO NOTHING",
        (name, utc_now()),
    )
    row = conn.execute("SELECT id, name FROM workspace WHERE name = ?", (name,)).fetchone()
    return Workspace(id=row["id"], name=row["name"])


def list_workspaces(conn: sqlite3.Connection) -> list[Workspace]:
    rows = conn.execute("SELECT id, name FROM workspace ORDER BY id")
    return [Workspace(id=r["id"], name=r["name"]) for r in rows]


def _check_packs(packs: Iterable[str]) -> list[str]:
    packs = sorted(set(packs))
    unknown = [p for p in packs if p not in PACKS]
    if unknown:
        raise ValueError(f"Unknown profile packs: {unknown}")
    return packs


def create_project(
    conn: sqlite3.Connection,
    workspace_id: int,
    name: str,
    context: str = "",
    packs: Iterable[str] = (),
    default_connection_id: int | None = None,
) -> Project:
    packs = _check_packs(packs)
    with transaction(conn):
        cursor = conn.execute(
            "INSERT INTO project (workspace_id, name, context, default_connection_id, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (workspace_id, name, context, default_connection_id, utc_now()),
        )
        conn.executemany(
            "INSERT INTO project_pack (project_id, pack) VALUES (?, ?)",
            [(cursor.lastrowid, p) for p in packs],
        )
    return get_project(conn, cursor.lastrowid)


def get_project(conn: sqlite3.Connection, project_id: int) -> Project:
    row = conn.execute("SELECT * FROM project WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise LookupError(project_id)
    packs = [
        r["pack"]
        for r in conn.execute(
            "SELECT pack FROM project_pack WHERE project_id = ? ORDER BY pack", (project_id,)
        )
    ]
    return Project(
        id=row["id"],
        workspace_id=row["workspace_id"],
        name=row["name"],
        context=row["context"],
        default_connection_id=row["default_connection_id"],
        packs=packs,
    )


def set_project_packs(conn: sqlite3.Connection, project_id: int, packs: Iterable[str]) -> Project:
    packs = _check_packs(packs)
    with transaction(conn):
        conn.execute("DELETE FROM project_pack WHERE project_id = ?", (project_id,))
        conn.executemany(
            "INSERT INTO project_pack (project_id, pack) VALUES (?, ?)",
            [(project_id, p) for p in packs],
        )
    return get_project(conn, project_id)
