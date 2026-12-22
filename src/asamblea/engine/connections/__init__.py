"""Stored connections and the provider that serves each one.

A connection stores provider, model and only a *reference* to the credential.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Literal

from pydantic import BaseModel

from asamblea.engine.connections.base import (
    CompletionRequest,
    CompletionResult,
    ConnectionNotAvailable,
    Provider,
)
from asamblea.engine.connections.demo import DEMO_MODEL, DemoProvider
from asamblea.engine.db import utc_now

ConnectionKind = Literal["demo", "claude_api", "openai_api", "claude_code"]

__all__ = [
    "CompletionRequest",
    "CompletionResult",
    "Connection",
    "ConnectionNotAvailable",
    "Provider",
    "ensure_demo_connection",
    "get_connection",
    "list_connections",
    "provider_for",
    "check_connection",
]


class Connection(BaseModel):
    id: int
    workspace_id: int
    name: str
    kind: ConnectionKind
    model: str
    credential_ref: str | None = None
    config: dict = {}


def _from_row(row: sqlite3.Row) -> Connection:
    return Connection(
        id=row["id"],
        workspace_id=row["workspace_id"],
        name=row["name"],
        kind=row["kind"],
        model=row["model"],
        credential_ref=row["credential_ref"],
        config=json.loads(row["config"]),
    )


def ensure_demo_connection(conn: sqlite3.Connection, workspace_id: int, name: str = "Demo") -> Connection:
    conn.execute(
        "INSERT INTO connection (workspace_id, name, kind, model, created_at) "
        "VALUES (?, ?, 'demo', ?, ?) ON CONFLICT (workspace_id, name) DO NOTHING",
        (workspace_id, name, DEMO_MODEL, utc_now()),
    )
    row = conn.execute(
        "SELECT * FROM connection WHERE workspace_id = ? AND name = ?", (workspace_id, name)
    ).fetchone()
    return _from_row(row)


def get_connection(conn: sqlite3.Connection, connection_id: int) -> Connection:
    row = conn.execute("SELECT * FROM connection WHERE id = ?", (connection_id,)).fetchone()
    if row is None:
        raise LookupError(connection_id)
    return _from_row(row)


def list_connections(conn: sqlite3.Connection, workspace_id: int) -> list[Connection]:
    rows = conn.execute(
        "SELECT * FROM connection WHERE workspace_id = ? ORDER BY name", (workspace_id,)
    )
    return [_from_row(r) for r in rows]


def provider_for(connection: Connection) -> Provider:
    if connection.kind == "demo":
        return DemoProvider()
    raise ConnectionNotAvailable(connection.kind)


def check_connection(connection: Connection) -> CompletionResult:
    """Make one small call to check that the connection answers."""
    return provider_for(connection).complete(
        CompletionRequest(task="connection_test", system="", prompt="ping")
    )
