"""Backup and restore of everything the app keeps: workspaces, projects, reviews,
minutes, the person's own profiles and connections.

Keys are never in it, because the database never holds them: a connection keeps
only a reference to the system keyring or the path of a Claude Code session
folder. The analysed folders are not in it, because the app only links them, but
what each review sent to the model is: the text of those files, the prompts and the
answers. So a backup is as private as the code it was used on, and it is created
readable by its owner only.

A backup is a consistent copy of the SQLite file, taken with SQLite's own backup,
so it can be made while the app is open. Restoring needs the app closed, and keeps
the data it replaces beside it.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from asamblea.engine.db import unknown_migrations

# Tables every Asamblea database has; a file without them is not a backup.
_REQUIRED_TABLES = {"schema_migration", "workspace", "project", "review"}


_SQLITE_HEADER = b"SQLite format 3\x00"


class NotABackup(ValueError):
    """The file is not an Asamblea database."""


class NewerBackup(ValueError):
    """The backup was made by a newer version of the app than this one."""


def _read_only(path: Path) -> sqlite3.Connection:
    """Open a database without being able to change it. The path goes in as a URI, so a
    "?" or a "#" in a folder name must not be read as part of the query."""
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


def create_private(path: Path) -> None:
    """Create an empty file only its owner can read (where the system has such
    permissions), failing if it already exists."""
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))


def make_backup(db_path: Path, target: Path) -> Path:
    """Copy the database to ``target`` (a file, or a folder to put it in)."""
    if target.is_dir():
        target = target / f"asamblea-{datetime.now():%Y-%m-%d-%H%M}.db"
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    source = _read_only(db_path)
    try:
        create_private(target)
    except BaseException:
        source.close()
        raise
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
            newer = unknown_migrations(conn)
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        raise NotABackup(str(error)) from None
    if not _REQUIRED_TABLES <= tables or not healthy:
        raise NotABackup(str(path))
    if newer:
        raise NewerBackup(str(path))


def _copy_current(db_path: Path, kept: Path) -> bool:
    """Keep a copy of the data about to be replaced. False if it cannot be read as a
    database: restoring is what a damaged database needs, so that must not stop it."""
    with open(db_path, "rb") as handle:
        header = handle.read(16)
    if header and header != _SQLITE_HEADER:
        return False  # not opened at all: SQLite would discard its write-ahead file
    create_private(kept)
    try:
        current = sqlite3.connect(db_path)
        saved = sqlite3.connect(kept)
        try:
            current.backup(saved)
        finally:
            saved.close()
            current.close()
    except sqlite3.DatabaseError:
        kept.unlink(missing_ok=True)
        return False
    return True


def _set_aside(db_path: Path, kept: Path) -> None:
    """Move a database that cannot be opened out of the way, untouched, with the
    write-ahead files SQLite keeps beside it: left behind, they would be applied to
    the restored data."""
    db_path.replace(kept)
    for suffix in ("-wal", "-shm"):
        beside = db_path.with_name(db_path.name + suffix)
        if beside.exists():
            beside.replace(kept.with_name(kept.name + suffix))


def restore_backup(db_path: Path, source: Path) -> Path | None:
    """Put the backup in place of the database. The app must be closed (the caller
    holds the data folder lock). Returns where the replaced data was kept, if any.
    A backup from an older version is brought up to date when the app starts; one from
    a newer version is refused."""
    check_backup(source)
    kept = None
    if db_path.exists():
        kept = db_path.with_name(f"{db_path.stem}-antes-de-restaurar-{datetime.now():%Y-%m-%d-%H%M%S}.db")
        if not _copy_current(db_path, kept):
            _set_aside(db_path, kept)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup = _read_only(source)
    target = sqlite3.connect(db_path)
    try:
        backup.backup(target)
    finally:
        target.close()
        backup.close()
    return kept
