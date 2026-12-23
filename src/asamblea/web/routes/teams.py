"""Teams of a workspace, made in Participantes, and the ones each project uses."""

from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel

from asamblea.engine import teams
from asamblea.web.deps import Db, not_found, require_workspace

router = APIRouter(prefix="/api")


class TeamInput(BaseModel):
    name: str
    profile_ids: list[str]


class ProjectTeamsInput(BaseModel):
    team_ids: list[int]
    usual_team_id: int | None = None




@router.get("/workspaces/{workspace_id}/teams")
def list_teams(db: Db, workspace_id: int) -> list[teams.Team]:
    require_workspace(db, workspace_id)
    return teams.list_teams(db, workspace_id)


@router.post("/workspaces/{workspace_id}/teams", status_code=201)
def create_team(db: Db, workspace_id: int, data: TeamInput) -> teams.Team:
    require_workspace(db, workspace_id)
    return teams.save_team(db, workspace_id, data.name, data.profile_ids)


@router.put("/teams/{team_id}")
def update_team(db: Db, team_id: int, data: TeamInput) -> teams.Team:
    team = teams.get_team(db, team_id)
    return teams.save_team(db, team.workspace_id, data.name, data.profile_ids, team_id=team_id)


@router.delete("/teams/{team_id}", status_code=204, response_class=Response)
def delete_team(db: Db, team_id: int) -> None:
    teams.get_team(db, team_id)
    teams.delete_team(db, team_id)


@router.get("/projects/{project_id}/teams")
def project_teams(db: Db, project_id: int) -> teams.ProjectTeams:
    if db.execute("SELECT 1 FROM project WHERE id = ?", (project_id,)).fetchone() is None:
        raise not_found()
    return teams.project_teams(db, project_id)


@router.put("/projects/{project_id}/teams")
def set_project_teams(db: Db, project_id: int, data: ProjectTeamsInput) -> teams.ProjectTeams:
    return teams.set_project_teams(db, project_id, data.team_ids, data.usual_team_id)
