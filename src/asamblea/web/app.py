"""FastAPI application. Routes are thin: they open the database and call the engine."""

from __future__ import annotations

import html
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from asamblea import __version__
from asamblea.config import Settings
from asamblea.engine import connections, profiles, tags, workspaces
from asamblea.engine.bootstrap import StartupReport, initialise
from asamblea.engine.db import connect
from asamblea.texts import load_texts, text
from asamblea.web.security import local_only_middleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.db_path)
        try:
            app.state.startup = initialise(conn)
        finally:
            conn.close()
        yield

    app = FastAPI(title="Asamblea", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.middleware("http")(local_only_middleware(extra_hosts=[settings.host]))
    _add_routes(app)
    return app


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """One SQLite connection per request, closed when the request ends."""
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlite3.Connection, Depends(get_db)]


def _not_found(key: str) -> HTTPException:
    return HTTPException(status_code=404, detail=text(key))


def _add_routes(app: FastAPI) -> None:
    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        # Placeholder until the interface of phase 3. Texts are escaped, never raw HTML.
        name, tagline, note = (
            html.escape(text(k)) for k in ("app.name", "app.tagline", "app.under_construction")
        )
        return (
            f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
            f"<title>{name}</title></head><body>"
            f"<h1>{name}</h1><p>{tagline}</p><p>{note}</p></body></html>"
        )

    @app.get("/api/health")
    def health(request: Request) -> dict:
        report: StartupReport = request.app.state.startup
        return {
            "status": "ok",
            "version": __version__,
            "fixed_tags": report.fixed_tags,
            "builtin_profiles": report.builtin_profiles,
        }

    @app.get("/api/texts")
    def interface_texts() -> dict:
        return load_texts()

    @app.get("/api/tags")
    def list_tags(db: Db) -> list[tags.Tag]:
        return tags.list_tags(db)

    @app.get("/api/profiles")
    def list_profiles(db: Db, project_id: int | None = None) -> list[profiles.Profile]:
        """The whole catalogue, or only what fits a project (its packs included)."""
        if project_id is None:
            return profiles.list_profiles(db)
        try:
            project = workspaces.get_project(db, project_id)
        except LookupError:
            raise HTTPException(status_code=404) from None
        return profiles.list_profiles(db, packs=project.packs)

    @app.get("/api/profiles/{profile_id}")
    def get_profile(db: Db, profile_id: str) -> profiles.Profile:
        try:
            return profiles.get_profile(db, profile_id)
        except profiles.ProfileNotFound:
            raise _not_found("errors.profile_not_found") from None

    @app.post("/api/profiles/{profile_id}/duplicate", status_code=201)
    def duplicate_profile(db: Db, profile_id: str) -> profiles.Profile:
        try:
            return profiles.duplicate_profile(db, profile_id)
        except profiles.ProfileNotFound:
            raise _not_found("errors.profile_not_found") from None

    @app.get("/api/workspaces")
    def list_workspaces(db: Db) -> list[workspaces.Workspace]:
        return workspaces.list_workspaces(db)

    @app.get("/api/workspaces/{workspace_id}/connections")
    def list_connections(db: Db, workspace_id: int) -> list[connections.Connection]:
        return connections.list_connections(db, workspace_id)

    @app.post("/api/connections/{connection_id}/check")
    def check_connection(db: Db, connection_id: int) -> connections.CompletionResult:
        try:
            connection = connections.get_connection(db, connection_id)
        except LookupError:
            raise _not_found("errors.connection_not_found") from None
        try:
            return connections.check_connection(connection)
        except connections.ConnectionNotAvailable:
            raise HTTPException(
                status_code=501, detail=text("errors.connection_not_available")
            ) from None
