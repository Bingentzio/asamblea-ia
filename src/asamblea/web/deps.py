"""Shared pieces for the routes: database connection per request and errors."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from asamblea.engine import workspaces
from asamblea.texts import text
from asamblea.web.jobs import ReviewJobs


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """One SQLite connection per request, closed when the request ends."""
    from asamblea.engine.db import connect

    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_jobs(request: Request) -> ReviewJobs:
    return request.app.state.jobs


Db = Annotated[sqlite3.Connection, Depends(get_db)]
Jobs = Annotated[ReviewJobs, Depends(get_jobs)]


def not_found(key: str = "errors.not_found") -> HTTPException:
    return HTTPException(status_code=404, detail=text(key))


def conflict(key: str, **values: object) -> HTTPException:
    return HTTPException(status_code=409, detail=text(key, **values))


def require_workspace(db: sqlite3.Connection, workspace_id: int) -> None:
    """404 unless the workspace exists."""
    if not any(w.id == workspace_id for w in workspaces.list_workspaces(db)):
        raise not_found()


class ArchiveInput(BaseModel):
    """Archive (hide from the lists) or bring back; used for projects and reviews."""

    archived: bool = True
