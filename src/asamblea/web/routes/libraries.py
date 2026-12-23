"""Libraries of a workspace, their linked folders and documents, and which ones a
project uses. Folders are checked by themselves when a library is shown and before
convening: there is no "refresh" button."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from asamblea.engine import library
from asamblea.texts import text
from asamblea.web.deps import Db, not_found, require_workspace

router = APIRouter(prefix="/api")


class LibraryInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    description: str = ""


class FolderInput(BaseModel):
    path: str


class ObsoleteInput(BaseModel):
    obsolete: bool


class LibraryView(BaseModel):
    library: library.Library
    documents: list[library.LibraryDocument]
    # Linked folders that are not there now (an unplugged disk): their index is kept.
    missing_folders: list[str]


def _invalid(error: library.LibraryError) -> HTTPException:
    return HTTPException(
        422, detail={"code": error.code, "message": text(f"errors.library.{error.code}", detail=error.detail)}
    )


def _get(db, library_id: int) -> library.Library:
    try:
        return library.get_library(db, library_id)
    except LookupError:
        raise not_found() from None


def _view(db, library_id: int, missing: tuple[str, ...] = ()) -> LibraryView:
    return LibraryView(
        library=_get(db, library_id),
        documents=library.list_documents(db, library_id),
        missing_folders=list(missing),
    )


@router.get("/workspaces/{workspace_id}/libraries")
def list_libraries(db: Db, workspace_id: int) -> list[library.Library]:
    require_workspace(db, workspace_id)
    library.sync_workspace(db, workspace_id)
    return library.list_libraries(db, workspace_id)


@router.post("/workspaces/{workspace_id}/libraries", status_code=201)
def create_library(db: Db, workspace_id: int, data: LibraryInput) -> library.Library:
    require_workspace(db, workspace_id)
    try:
        return library.create_library(db, workspace_id, data.name, data.description)
    except library.LibraryError as error:
        raise _invalid(error) from None


@router.get("/libraries/{library_id}")
def get_library(db: Db, library_id: int) -> LibraryView:
    _get(db, library_id)
    report = library.sync_library(db, library_id)
    return _view(db, library_id, report.missing_folders)


@router.put("/libraries/{library_id}")
def update_library(db: Db, library_id: int, data: LibraryInput) -> library.Library:
    _get(db, library_id)
    try:
        return library.update_library(db, library_id, data.name, data.description)
    except library.LibraryError as error:
        raise _invalid(error) from None


@router.delete("/libraries/{library_id}", status_code=204, response_class=Response)
def delete_library(db: Db, library_id: int) -> None:
    """Only the link and its index go: the files are not touched."""
    _get(db, library_id)
    library.delete_library(db, library_id)


@router.post("/libraries/{library_id}/folders")
def add_folder(db: Db, library_id: int, data: FolderInput) -> LibraryView:
    _get(db, library_id)
    try:
        library.add_folder(db, library_id, data.path.strip())
    except library.LibraryError as error:
        raise _invalid(error) from None
    return _view(db, library_id)


@router.post("/libraries/{library_id}/folders/remove")
def remove_folder(db: Db, library_id: int, data: FolderInput) -> LibraryView:
    """Only the link and its index go: the folder and its files are not touched."""
    _get(db, library_id)
    try:
        library.remove_folder(db, library_id, data.path)
    except LookupError:
        raise not_found() from None
    return _view(db, library_id)


@router.put("/library-documents/{document_id}/obsolete")
def set_obsolete(db: Db, document_id: int, data: ObsoleteInput) -> library.LibraryDocument:
    try:
        return library.set_obsolete(db, document_id, data.obsolete)
    except LookupError:
        raise not_found() from None


# --- what a project uses -----------------------------------------------------------------


class ProjectLibrariesView(BaseModel):
    chosen: list[library.ProjectLibrary]
    # Every document the project uses, for unticking before convening.
    documents: list[library.LibraryDocument]


def _project_workspace(db, project_id: int) -> int:
    row = db.execute("SELECT workspace_id FROM project WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise not_found()
    return row[0]


@router.get("/projects/{project_id}/libraries")
def project_libraries(db: Db, project_id: int) -> ProjectLibrariesView:
    _project_workspace(db, project_id)
    library.sync_project(db, project_id)
    return ProjectLibrariesView(
        chosen=library.project_libraries(db, project_id),
        documents=library.project_documents(db, project_id),
    )


@router.put("/projects/{project_id}/libraries")
def set_project_libraries(
    db: Db, project_id: int, data: list[library.ProjectLibrary]
) -> ProjectLibrariesView:
    _project_workspace(db, project_id)
    try:
        library.set_project_libraries(db, project_id, data)
    except library.LibraryError as error:
        raise _invalid(error) from None
    return project_libraries(db, project_id)
