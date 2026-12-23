"""Teams: groups of profiles that are convened together with one click.

Teams are made in Participantes, for the whole workspace, and each project says which ones
it uses and which is its usual one, whose members come chosen when convening there.
A team only remembers who is in it. A built-in profile the person changed is in the
team as its copy, so the team always convenes what the catalogue shows.
"""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.reviews import MAX_SPEAKERS


class TeamError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Team(BaseModel):
    id: int
    workspace_id: int
    name: str
    profile_ids: list[str]
    projects: list[str] = []  # The projects that use it, in Participantes.


def _members(conn: sqlite3.Connection, team_id: int) -> list[str]:
    # A built-in profile replaced by the person's copy is convened as the copy.
    rows = conn.execute(
        "SELECT COALESCE(("
        "  SELECT c.id FROM profile c WHERE c.source_profile_id = m.profile_id AND c.is_builtin = 0"
        "  ORDER BY c.id LIMIT 1), m.profile_id)"
        " FROM team_member m WHERE m.team_id = ? ORDER BY m.position",
        (team_id,),
    )
    return [r[0] for r in rows]


def list_teams(conn: sqlite3.Connection, workspace_id: int) -> list[Team]:
    rows = conn.execute(
        "SELECT id, workspace_id, name FROM team WHERE workspace_id = ? ORDER BY name COLLATE NOCASE",
        (workspace_id,),
    ).fetchall()
    return [
        Team(
            id=r[0],
            workspace_id=r[1],
            name=r[2],
            profile_ids=_members(conn, r[0]),
            projects=_projects(conn, r[0]),
        )
        for r in rows
    ]


def _projects(conn: sqlite3.Connection, team_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT p.name FROM project_team pt JOIN project p ON p.id = pt.project_id"
        " WHERE pt.team_id = ? AND p.archived_at IS NULL ORDER BY p.name COLLATE NOCASE",
        (team_id,),
    )
    return [r[0] for r in rows]


def get_team(conn: sqlite3.Connection, team_id: int) -> Team:
    row = conn.execute("SELECT id, workspace_id, name FROM team WHERE id = ?", (team_id,)).fetchone()
    if row is None:
        raise LookupError(team_id)
    return Team(id=row[0], workspace_id=row[1], name=row[2], profile_ids=_members(conn, row[0]))


def _check(conn: sqlite3.Connection, name: str, profile_ids: list[str]) -> None:
    if not name.strip():
        raise TeamError("name_required")
    if not profile_ids:
        raise TeamError("empty")
    if len(profile_ids) > MAX_SPEAKERS or len(set(profile_ids)) != len(profile_ids):
        raise TeamError("size", str(MAX_SPEAKERS))
    known = {r[0] for r in conn.execute(
        f"SELECT id FROM profile WHERE id IN ({','.join('?' * len(profile_ids))})", profile_ids
    )}
    missing = [p for p in profile_ids if p not in known]
    if missing:
        raise TeamError("profile_missing", ", ".join(missing))


def save_team(
    conn: sqlite3.Connection, workspace_id: int, name: str, profile_ids: list[str], team_id: int | None = None
) -> Team:
    """Create a team, or replace the name and members of an existing one."""
    name = name.strip()
    _check(conn, name, profile_ids)
    taken = conn.execute(
        "SELECT id FROM team WHERE workspace_id = ? AND name = ? COLLATE NOCASE AND id IS NOT ?",
        (workspace_id, name, team_id),
    ).fetchone()
    if taken:
        raise TeamError("name_taken", name)
    with transaction(conn):
        if team_id is None:
            team_id = conn.execute(
                "INSERT INTO team (workspace_id, name, created_at) VALUES (?, ?, ?)",
                (workspace_id, name, utc_now()),
            ).lastrowid
        else:
            conn.execute("UPDATE team SET name = ? WHERE id = ?", (name, team_id))
            conn.execute("DELETE FROM team_member WHERE team_id = ?", (team_id,))
        conn.executemany(
            "INSERT INTO team_member (team_id, profile_id, position) VALUES (?, ?, ?)",
            [(team_id, pid, n) for n, pid in enumerate(profile_ids)],
        )
    return get_team(conn, team_id)


def delete_team(conn: sqlite3.Connection, team_id: int) -> None:
    """Only the group goes: the profiles stay in the catalogue."""
    with transaction(conn):
        conn.execute("DELETE FROM team WHERE id = ?", (team_id,))


class ProjectTeams(BaseModel):
    """The teams a project uses, in name order, and its usual one (None: the default speakers)."""

    teams: list[Team]
    usual_team_id: int | None


def project_teams(conn: sqlite3.Connection, project_id: int) -> ProjectTeams:
    rows = conn.execute(
        "SELECT t.id, t.workspace_id, t.name, pt.is_usual"
        " FROM project_team pt JOIN team t ON t.id = pt.team_id"
        " WHERE pt.project_id = ? ORDER BY t.name COLLATE NOCASE",
        (project_id,),
    ).fetchall()
    return ProjectTeams(
        teams=[Team(id=r[0], workspace_id=r[1], name=r[2], profile_ids=_members(conn, r[0])) for r in rows],
        usual_team_id=next((r[0] for r in rows if r[3]), None),
    )


def set_project_teams(
    conn: sqlite3.Connection, project_id: int, team_ids: list[int], usual_team_id: int | None = None
) -> ProjectTeams:
    """Replace the teams a project uses. They must be of its workspace; the usual one, one of them."""
    project = conn.execute("SELECT workspace_id FROM project WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        raise LookupError(project_id)
    team_ids = list(dict.fromkeys(team_ids))
    if usual_team_id is not None and usual_team_id not in team_ids:
        raise TeamError("usual_not_chosen")
    if team_ids:
        found = {r[0] for r in conn.execute(
            f"SELECT id FROM team WHERE workspace_id = ? AND id IN ({','.join('?' * len(team_ids))})",
            (project[0], *team_ids),
        )}
        if len(found) != len(team_ids):
            raise TeamError("team_missing")
    with transaction(conn):
        conn.execute("DELETE FROM project_team WHERE project_id = ?", (project_id,))
        conn.executemany(
            "INSERT INTO project_team (project_id, team_id, is_usual) VALUES (?, ?, ?)",
            [(project_id, tid, int(tid == usual_team_id)) for tid in team_ids],
        )
    return project_teams(conn, project_id)
