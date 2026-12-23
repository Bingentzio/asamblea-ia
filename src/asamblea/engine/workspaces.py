"""Workspaces and projects.

A workspace (for example Personal or Work) fully separates connections,
libraries, projects and history. A project belongs to one workspace.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound, UserError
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
    # Folders the app reads. It never writes to them or runs anything in them.
    folders: list[str] = []
    ignore_patterns: list[str] = []
    priorities: str = ""
    # Archived projects leave the menu but keep everything; they can come back.
    archived: bool = False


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


class ProjectError(UserError):
    """Something the person can fix, such as a name in use."""

    area = "project"


class UnknownPack(ValueError):
    """A project asked for a pack of profiles that does not exist."""


def _check_packs(packs: Iterable[str]) -> list[str]:
    packs = sorted(set(packs))
    unknown = [p for p in packs if p not in PACKS]
    if unknown:
        raise UnknownPack(", ".join(unknown))
    return packs


def _check_folders(folders: Iterable[str | Path]) -> list[str]:
    checked: list[str] = []
    for folder in folders:
        expanded = Path(str(folder).strip()).expanduser()
        # A blank or relative path would resolve against wherever the server started.
        if not str(folder).strip() or not expanded.is_absolute():
            raise NotADirectoryError(str(folder))
        path = expanded.resolve()
        if not path.is_dir():
            raise NotADirectoryError(str(folder))
        checked.append(str(path))
    return checked


def _check_name(
    conn: sqlite3.Connection, workspace_id: int, name: str, project_id: int | None = None
) -> None:
    """Archived projects count too: they keep their name."""
    taken = conn.execute(
        "SELECT 1 FROM project WHERE workspace_id = ? AND name = ? AND id IS NOT ?",
        (workspace_id, name, project_id),
    ).fetchone()
    if taken:
        raise ProjectError("name_taken", name)


def create_project(
    conn: sqlite3.Connection,
    workspace_id: int,
    name: str,
    context: str = "",
    packs: Iterable[str] = (),
    default_connection_id: int | None = None,
    folders: Iterable[str | Path] = (),
    ignore_patterns: Iterable[str] = (),
    priorities: str = "",
) -> Project:
    packs = _check_packs(packs)
    folders = _check_folders(folders)
    with transaction(conn):
        _check_name(conn, workspace_id, name)
        cursor = conn.execute(
            "INSERT INTO project (workspace_id, name, context, default_connection_id,"
            " ignore_patterns, priorities, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                workspace_id,
                name,
                context,
                default_connection_id,
                json.dumps(list(ignore_patterns)),
                priorities,
                utc_now(),
            ),
        )
        project_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO project_pack (project_id, pack) VALUES (?, ?)",
            [(project_id, p) for p in packs],
        )
        conn.executemany(
            "INSERT INTO project_folder (project_id, path) VALUES (?, ?)",
            [(project_id, f) for f in folders],
        )
    return get_project(conn, project_id)


def get_project(conn: sqlite3.Connection, project_id: int) -> Project:
    row = conn.execute("SELECT * FROM project WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise NotFound(project_id)
    packs = [
        r["pack"]
        for r in conn.execute(
            "SELECT pack FROM project_pack WHERE project_id = ? ORDER BY pack", (project_id,)
        )
    ]
    folders = [
        r["path"]
        for r in conn.execute(
            "SELECT path FROM project_folder WHERE project_id = ? ORDER BY id", (project_id,)
        )
    ]
    return Project(
        id=row["id"],
        workspace_id=row["workspace_id"],
        name=row["name"],
        context=row["context"],
        default_connection_id=row["default_connection_id"],
        packs=packs,
        folders=folders,
        ignore_patterns=json.loads(row["ignore_patterns"]),
        priorities=row["priorities"],
        archived=row["archived_at"] is not None,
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


def set_project_folders(
    conn: sqlite3.Connection, project_id: int, folders: Iterable[str | Path]
) -> Project:
    folders = _check_folders(folders)
    with transaction(conn):
        conn.execute("DELETE FROM project_folder WHERE project_id = ?", (project_id,))
        conn.executemany(
            "INSERT INTO project_folder (project_id, path) VALUES (?, ?)",
            [(project_id, f) for f in folders],
        )
    return get_project(conn, project_id)


def list_projects(conn: sqlite3.Connection, workspace_id: int) -> list[Project]:
    """Every project of the workspace, archived ones included (they say so)."""
    ids = [
        r["id"]
        for r in conn.execute(
            "SELECT id FROM project WHERE workspace_id = ? ORDER BY name", (workspace_id,)
        )
    ]
    return [get_project(conn, project_id) for project_id in ids]


def update_project(
    conn: sqlite3.Connection,
    project_id: int,
    name: str,
    context: str = "",
    priorities: str = "",
    folders: Iterable[str | Path] = (),
    ignore_patterns: Iterable[str] = (),
    packs: Iterable[str] = (),
) -> Project:
    """Replace the editable fields of a project in one go."""
    packs = _check_packs(packs)
    folders = _check_folders(folders)
    with transaction(conn):
        _check_name(conn, get_project(conn, project_id).workspace_id, name, project_id)
        conn.execute(
            "UPDATE project SET name = ?, context = ?, priorities = ?, ignore_patterns = ?"
            " WHERE id = ?",
            (name, context, priorities, json.dumps(list(ignore_patterns)), project_id),
        )
        conn.execute("DELETE FROM project_pack WHERE project_id = ?", (project_id,))
        conn.executemany(
            "INSERT INTO project_pack (project_id, pack) VALUES (?, ?)",
            [(project_id, p) for p in packs],
        )
        conn.execute("DELETE FROM project_folder WHERE project_id = ?", (project_id,))
        conn.executemany(
            "INSERT INTO project_folder (project_id, path) VALUES (?, ?)",
            [(project_id, f) for f in folders],
        )
    return get_project(conn, project_id)


# --- archiving and deleting -----------------------------------------------------------------


class ProjectNameMismatch(ValueError):
    """Deleting a project needs its exact name, typed by the person."""


def archive_project(conn: sqlite3.Connection, project_id: int, archived: bool = True) -> Project:
    """Hide the project from the menu, or bring it back. Nothing is deleted."""
    get_project(conn, project_id)
    with transaction(conn):
        conn.execute(
            "UPDATE project SET archived_at = ? WHERE id = ?",
            (utc_now() if archived else None, project_id),
        )
    return get_project(conn, project_id)


def check_project_name(conn: sqlite3.Connection, project_id: int, confirm_name: str) -> None:
    """The name typed to confirm a deletion must be the project's exact name."""
    project = get_project(conn, project_id)
    if confirm_name.strip() != project.name:
        raise ProjectNameMismatch(project.name)


def delete_project(conn: sqlite3.Connection, project_id: int, confirm_name: str) -> None:
    """Delete the project with all its reviews and minutes, approved ones too.

    The only way approved minutes are ever deleted: the person types the
    project's name. The folders it read are never touched; only the app's own
    records go.
    """
    check_project_name(conn, project_id, confirm_name)
    with transaction(conn):
        conn.execute(
            "INSERT INTO deletion_permit (review_id) SELECT id FROM review WHERE project_id = ?",
            (project_id,),
        )
        conn.execute("DELETE FROM project WHERE id = ?", (project_id,))
        conn.execute("DELETE FROM deletion_permit")
