"""Texts, tags, profiles and connections: what the interface reads to build its screens."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from asamblea import __version__
from asamblea.engine import connections, profiles, tags, workspaces
from asamblea.engine.bootstrap import StartupReport
from asamblea.texts import load_texts, text
from asamblea.web.deps import Db, not_found

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request) -> dict:
    report: StartupReport = request.app.state.startup
    return {
        "status": "ok",
        "version": __version__,
        "fixed_tags": report.fixed_tags,
        "builtin_profiles": report.builtin_profiles,
    }


@router.get("/texts")
def interface_texts() -> dict:
    return load_texts()


@router.get("/tags")
def list_tags(db: Db) -> list[tags.Tag]:
    return tags.list_tags(db)


@router.get("/profiles")
def list_profiles(db: Db, project_id: int | None = None) -> list[profiles.Profile]:
    """The whole catalogue, or only what fits a project (its packs included)."""
    if project_id is None:
        return profiles.list_profiles(db)
    try:
        project = workspaces.get_project(db, project_id)
    except LookupError:
        raise not_found() from None
    return profiles.list_profiles(db, packs=project.packs)


@router.get("/profiles/{profile_id}")
def get_profile(db: Db, profile_id: str) -> profiles.Profile:
    try:
        return profiles.get_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None


@router.post("/profiles/{profile_id}/duplicate", status_code=201)
def duplicate_profile(db: Db, profile_id: str) -> profiles.Profile:
    try:
        return profiles.duplicate_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None


@router.get("/workspaces")
def list_workspaces(db: Db) -> list[workspaces.Workspace]:
    return workspaces.list_workspaces(db)


@router.get("/workspaces/{workspace_id}/connections")
def list_connections(db: Db, workspace_id: int) -> list[connections.Connection]:
    return connections.list_connections(db, workspace_id)


@router.post("/connections/{connection_id}/check")
def check_connection(db: Db, connection_id: int) -> connections.CompletionResult:
    try:
        connection = connections.get_connection(db, connection_id)
    except LookupError:
        raise not_found("errors.connection_not_found") from None
    try:
        return connections.check_connection(connection)
    except connections.ConnectionNotAvailable:
        raise HTTPException(status_code=501, detail=text("errors.connection_not_available")) from None
