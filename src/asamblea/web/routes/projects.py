"""Projects of a workspace, and what would be sent if a review were convened now."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from asamblea.engine import reviews, workspaces
from asamblea.engine.connections import list_connections
from asamblea.engine.context import MAX_CONTEXT_BUDGET, MAX_CONTEXT_CHARS, MIN_CONTEXT_BUDGET
from asamblea.engine.materials import file_kind
from asamblea.texts import text
from asamblea.web.deps import ArchiveInput, Db, Jobs, conflict, not_found, require_workspace
from asamblea.web.jobs import ReviewBusy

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
    require_workspace(db, workspace_id)
    return workspaces.list_projects(db, workspace_id)


@router.post("/workspaces/{workspace_id}/projects", status_code=201)
def create_project(db: Db, workspace_id: int, data: ProjectInput) -> workspaces.Project:
    require_workspace(db, workspace_id)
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
    return workspaces.get_project(db, project_id)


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
    # Its kind of material (docs, frontend, backend, tests, config, other): who reads it.
    kind: str


class ProjectFiles(BaseModel):
    # Every readable file of the project's folders, in the order they are sent.
    files: list[ContextFile]
    # Files never sent because they hold secrets, by their name or by what is in them.
    withheld: list[str] = []
    # Text files that cannot be read: too big, or not UTF-8.
    unread: list[str] = []
    # Characters sent whole by default, and the bounds the person can choose between.
    budget: int = MAX_CONTEXT_CHARS
    min_budget: int = MIN_CONTEXT_BUDGET
    max_budget: int = MAX_CONTEXT_BUDGET


@router.get("/projects/{project_id}/files")
def project_files(db: Db, project_id: int) -> ProjectFiles:
    """What could be sent. The page ticks and unticks; the convocation says which."""
    get_project(db, project_id)
    withheld: list[str] = []
    unread: list[str] = []
    try:
        files = reviews.context_files(db, project_id, withheld, unread)
    except NotADirectoryError as error:
        raise _invalid(error) from None
    return ProjectFiles(
        withheld=sorted(withheld),
        unread=sorted(unread),
        files=[ContextFile(path=f.path, size=len(f.content), kind=file_kind(f.path)) for f in files]
    )


@router.get("/projects/{project_id}/reviews")
def list_reviews(db: Db, project_id: int) -> list[reviews.ReviewSummary]:
    if db.execute("SELECT 1 FROM project WHERE id = ?", (project_id,)).fetchone() is None:
        raise not_found()
    return reviews.list_reviews(db, project_id)


# --- archiving and deleting -------------------------------------------------------------------


class DeleteInput(BaseModel):
    # The project's name, typed by the person to confirm.
    name: str


@router.post("/projects/{project_id}/archive")
def archive_project(db: Db, project_id: int, data: ArchiveInput) -> workspaces.Project:
    get_project(db, project_id)
    return workspaces.archive_project(db, project_id, data.archived)


@router.delete("/projects/{project_id}", status_code=204, response_class=Response)
def delete_project(db: Db, jobs: Jobs, project_id: int, data: DeleteInput) -> None:
    """Delete the project and everything in the app about it. Its folders are not touched."""
    get_project(db, project_id)

    def project_reviews() -> list[int]:
        return [r["id"] for r in db.execute("SELECT id FROM review WHERE project_id = ?", (project_id,))]

    try:
        # A wrong name is said first, whatever else is going on.
        workspaces.check_project_name(db, project_id, data.name)
        # None of its reviews may start while the project goes.
        with jobs.idle(project_reviews, no_questions=True):
            workspaces.delete_project(db, project_id, data.name)
    except ReviewBusy:
        raise conflict("errors.project_has_running_review") from None
    except workspaces.ProjectNameMismatch:
        raise HTTPException(422, detail=text("errors.project_name_mismatch")) from None
