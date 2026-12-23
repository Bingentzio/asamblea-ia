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
    ProviderError,
)
from asamblea.engine.connections.claude_code import (
    DEFAULT_MODEL as CLAUDE_CODE_DEFAULT_MODEL,
)
from asamblea.engine.connections.claude_code import (
    AccountStatus,
    ClaudeCodeMissing,
    ClaudeCodeProvider,
    login_command,
)
from asamblea.engine.connections.demo import DEMO_MODEL, DemoProvider
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound, UserError

ConnectionKind = Literal["demo", "claude_api", "openai_api", "claude_code"]

# Connections whose speakers can open the review's files themselves (Read, Grep).
FILE_READING_KINDS = frozenset({"claude_code"})


# What the secretary writes with on a Claude Code connection that names no model: listing
# findings and writing minutes is ordering work, and the largest prompt of a review.
SECRETARY_MODEL = "sonnet"


def reads_files(kind: str) -> bool:
    return kind in FILE_READING_KINDS

__all__ = [
    "AccountStatus",
    "ClaudeCodeMissing",
    "CompletionRequest",
    "CompletionResult",
    "Connection",
    "ConnectionSetupError",
    "ConnectionNotAvailable",
    "Provider",
    "ProviderError",
    "account_of",
    "create_claude_code_connection",
    "delete_connection",
    "ensure_demo_connection",
    "login_command_for",
    "get_connection",
    "kind_of",
    "list_connections",
    "provider_for",
    "reads_files",
    "check_connection",
]


class ConnectionSetupError(UserError):
    """A connection cannot be created or removed. ``code`` names the text to show."""

    area = "connection"


class ConnectionNotFound(NotFound):
    text_key = "errors.connection_not_found"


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


def create_claude_code_connection(
    conn: sqlite3.Connection,
    workspace_id: int,
    name: str,
    model: str = CLAUDE_CODE_DEFAULT_MODEL,
    config_dir: str | None = None,
) -> Connection:
    """Store a Claude Code connection: its model and, if any, the folder of its session.

    The folder is where the person signed in with ``CLAUDE_CONFIG_DIR=<folder> claude
    auth login``; with none, the usual session of their Claude Code is used.
    """
    name = name.strip()
    if not name:
        raise ConnectionSetupError("name_missing")
    config = {"config_dir": config_dir.strip()} if config_dir and config_dir.strip() else {}
    model = model.strip() or CLAUDE_CODE_DEFAULT_MODEL
    try:
        with transaction(conn):
            row_id = conn.execute(
                "INSERT INTO connection (workspace_id, name, kind, model, config, created_at)"
                " VALUES (?, ?, 'claude_code', ?, ?, ?)",
                (workspace_id, name, model, json.dumps(config), utc_now()),
            ).lastrowid
    except sqlite3.IntegrityError:
        raise ConnectionSetupError("name_taken") from None
    return get_connection(conn, row_id)


def delete_connection(conn: sqlite3.Connection, connection_id: int) -> None:
    """Remove a connection. The demo one stays: the sample project uses it."""
    connection = get_connection(conn, connection_id)
    if connection.kind == "demo":
        raise ConnectionSetupError("demo_stays")
    with transaction(conn):
        # A review that is not finished could never be resumed without its connection.
        in_use = conn.execute(
            "SELECT 1 FROM review WHERE connection_id = ? AND status NOT IN ('minutes_draft', 'approved')",
            (connection_id,),
        ).fetchone()
        if in_use:
            raise ConnectionSetupError("in_use")
        conn.execute("DELETE FROM connection WHERE id = ?", (connection_id,))


def get_connection(conn: sqlite3.Connection, connection_id: int) -> Connection:
    row = conn.execute("SELECT * FROM connection WHERE id = ?", (connection_id,)).fetchone()
    if row is None:
        raise ConnectionNotFound(connection_id)
    return _from_row(row)


def kind_of(conn: sqlite3.Connection, connection_id: int | None) -> str | None:
    """The connection's kind (demo, claude_code...), or None if there is none or it was removed."""
    if connection_id is None:
        return None
    row = conn.execute("SELECT kind FROM connection WHERE id = ?", (connection_id,)).fetchone()
    return row["kind"] if row else None


def list_connections(conn: sqlite3.Connection, workspace_id: int) -> list[Connection]:
    rows = conn.execute(
        "SELECT * FROM connection WHERE workspace_id = ? ORDER BY name", (workspace_id,)
    )
    return [_from_row(r) for r in rows]


def provider_for(connection: Connection) -> Provider:
    if connection.kind == "demo":
        return DemoProvider()
    if connection.kind == "claude_code":
        return ClaudeCodeProvider(connection.model, connection.config.get("config_dir"))
    raise ConnectionNotAvailable(connection.kind)


def account_of(connection: Connection) -> AccountStatus | None:
    """Who is signed in, for connections that use a session; None for the others."""
    if connection.kind != "claude_code":
        return None
    return ClaudeCodeProvider(connection.model, connection.config.get("config_dir")).account()


def login_command_for(connection: Connection) -> str | None:
    if connection.kind != "claude_code":
        return None
    return login_command(connection.config.get("config_dir"))


def check_connection(connection: Connection) -> CompletionResult:
    """Make one small call to check that the connection answers."""
    return provider_for(connection).complete(
        CompletionRequest(
            task="connection_test",
            system="You check that a connection works.",
            prompt='Answer only with the word "ok".',
        )
    )
