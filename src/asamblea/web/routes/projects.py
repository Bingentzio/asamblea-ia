"""Projects of a workspace, and what would be sent if a review were convened now."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from asamblea.engine import reviews, workspaces
from asamblea.engine.connections import list_connections
from asamblea.engine.context import MAX_CONTEXT_BUDGET, MAX_CONTEXT_CHARS, MIN_CONTEXT_BUDGET
from asamblea.texts import text
from asamblea.web.deps import Db, not_found

router = APIRouter(prefix="/api")


class ProjectInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    context: str = ""
    priorities: str = ""
    folders: list[str] = []
    ignore_patterns: list[str] = []
    packs: list[str] = []


def _invalid(error: Exception) -> HTTPException:
    if isinstance(error, NotADirectoryError):
        return HTTPException(422, detail=text("errors.folder_not_found", path=str(error)))
    if isinstance(error, workspaces.UnknownPack):
        return HTTPException(422, detail=text("errors.unknown_pack", packs=str(error)))
    raise error


@router.get("/workspaces/{workspace_id}/projects")
def list_projects(db: Db, workspace_id: int) -> list[workspaces.Project]:
    return workspaces.list_projects(db, workspace_id)


@router.post("/workspaces/{workspace_id}/projects", status_code=201)
def create_project(db: Db, workspace_id: int, data: ProjectInput) -> workspaces.Project:
    if not any(w.id == workspace_id for w in workspaces.list_workspaces(db)):
        raise not_found()
    # A new project starts with the workspace's first connection (the demo one at first).
    connections = list_connections(db, workspace_id)
    try:
        return workspaces.create_project(
            db,
            workspace_id,
            default_connection_id=connections[0].id if connections else None,
            **data.model_dump(),
        )
    except (NotADirectoryError, workspaces.UnknownPack) as error:
        raise _invalid(error) from None


@router.get("/projects/{project_id}")
def get_project(db: Db, project_id: int) -> workspaces.Project:
    try:
        return workspaces.get_project(db, project_id)
    except LookupError:
        raise not_found() from None


@router.put("/projects/{project_id}")
def update_project(db: Db, project_id: int, data: ProjectInput) -> workspaces.Project:
    get_project(db, project_id)
    try:
        return workspaces.update_project(db, project_id, **data.model_dump())
    except (NotADirectoryError, workspaces.UnknownPack) as error:
        raise _invalid(error) from None


class ContextFile(BaseModel):
    path: str
    size: int


class ProjectFiles(BaseModel):
    # Every readable file of the project's folders, in the order they are sent.
    files: list[ContextFile]
    # Characters sent whole by default, and the bounds the person can choose between.
    budget: int = MAX_CONTEXT_CHARS
    min_budget: int = MIN_CONTEXT_BUDGET
    max_budget: int = MAX_CONTEXT_BUDGET


@router.get("/projects/{project_id}/files")
def project_files(db: Db, project_id: int) -> ProjectFiles:
    """What could be sent. The page ticks and unticks; the convocation says which."""
    get_project(db, project_id)
    try:
        files = reviews.context_files(db, project_id)
    except NotADirectoryError as error:
        raise _invalid(error) from None
    return ProjectFiles(files=[ContextFile(path=f.path, size=len(f.content)) for f in files])


@router.get("/projects/{project_id}/reviews")
def list_reviews(db: Db, project_id: int) -> list[reviews.ReviewSummary]:
    return reviews.list_reviews(db, project_id)
