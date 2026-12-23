"""Teams of a workspace: groups of profiles convened with one click."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from asamblea.engine import teams
from asamblea.texts import text
from asamblea.web.deps import Db, not_found, require_workspace

router = APIRouter(prefix="/api")


class TeamInput(BaseModel):
    name: str
    profile_ids: list[str]


def _invalid(error: teams.TeamError) -> HTTPException:
    return HTTPException(
        422, detail={"code": error.code, "message": text(f"errors.team.{error.code}", detail=error.detail)}
    )


@router.get("/workspaces/{workspace_id}/teams")
def list_teams(db: Db, workspace_id: int) -> list[teams.Team]:
    require_workspace(db, workspace_id)
    return teams.list_teams(db, workspace_id)


@router.post("/workspaces/{workspace_id}/teams", status_code=201)
def create_team(db: Db, workspace_id: int, data: TeamInput) -> teams.Team:
    require_workspace(db, workspace_id)
    try:
        return teams.save_team(db, workspace_id, data.name, data.profile_ids)
    except teams.TeamError as error:
        raise _invalid(error) from None


@router.put("/teams/{team_id}")
def update_team(db: Db, team_id: int, data: TeamInput) -> teams.Team:
    try:
        team = teams.get_team(db, team_id)
    except LookupError:
        raise not_found() from None
    try:
        return teams.save_team(db, team.workspace_id, data.name, data.profile_ids, team_id=team_id)
    except teams.TeamError as error:
        raise _invalid(error) from None


@router.delete("/teams/{team_id}", status_code=204, response_class=Response)
def delete_team(db: Db, team_id: int) -> None:
    try:
        teams.get_team(db, team_id)
    except LookupError:
        raise not_found() from None
    teams.delete_team(db, team_id)
