"""Backup and restore of everything the app keeps: workspaces, projects, reviews,
minutes, the person's own profiles and connections.

Keys are never in it, because the database never holds them: a connection keeps
only a reference to the system keyring or the path of a Claude Code session
folder. The analysed code and documents are not in it either: the app only links
their folders.

A backup is a consistent copy of the SQLite file, taken with SQLite's own backup,
so it can be made while the app is open. Restoring needs the app closed, and keeps
the data it replaces beside it.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

# Tables every Asamblea database has; a file without them is not a backup.
_REQUIRED_TABLES = {"schema_migration", "workspace", "project", "review"}


class NotABackup(ValueError):
    """The file is not an Asamblea database."""


def _read_only(path: Path) -> sqlite3.Connection:
    """Open a database without being able to change it. The path goes in as a URI, so a
    "?" or a "#" in a folder name must not be read as part of the query."""
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


def make_backup(db_path: Path, target: Path) -> Path:
    """Copy the database to ``target`` (a file, or a folder to put it in)."""
    if target.is_dir():
        target = target / f"asamblea-{datetime.now():%Y-%m-%d-%H%M}.db"
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    source = _read_only(db_path)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    except BaseException:
        copy.close()
        target.unlink(missing_ok=True)  # never leave half a copy that looks like a backup
        raise
    finally:
        copy.close()
        source.close()
    return target


def check_backup(path: Path) -> None:
    try:
        conn = _read_only(path)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            healthy = conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        raise NotABackup(str(error)) from None
    if not _REQUIRED_TABLES <= tables or not healthy:
        raise NotABackup(str(path))


def restore_backup(db_path: Path, source: Path) -> Path | None:
    """Put the backup in place of the database. The app must be closed (the caller
    holds the data folder lock). Returns where the replaced data was kept, if any.
    A backup from an older version is brought up to date when the app starts."""
    check_backup(source)
    kept = None
    if db_path.exists():
        kept = db_path.with_name(f"{db_path.stem}-antes-de-restaurar-{datetime.now():%Y-%m-%d-%H%M%S}.db")
        current = sqlite3.connect(db_path)
        saved = sqlite3.connect(kept)
        try:
            current.backup(saved)
        finally:
            saved.close()
            current.close()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup = _read_only(source)
    target = sqlite3.connect(db_path)
    try:
        backup.backup(target)
    finally:
        target.close()
        backup.close()
    return kept
