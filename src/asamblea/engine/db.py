"""SQLite access and schema migrations.

Migrations are plain SQL files in ``migrations/`` named ``NNNN_description.sql``.
They are applied in order, each one inside its own transaction, and recorded in
``schema_migration`` with a checksum. An applied migration is never edited: add a
new one. If an applied file changes anyway, ``migrate`` refuses to go on.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

_MIGRATION_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _keep_private(path: Path) -> None:
    """The database holds the text of the files sent to the model: only its owner
    reads it. SQLite gives its write-ahead files the same permissions. Does nothing
    where the system has no such permissions."""
    try:
        if not path.exists():
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600))
        elif path.stat().st_mode & 0o077:
            path.chmod(0o600)
    except OSError:
        pass


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection in autocommit mode; use ``transaction()`` to group writes.

    A connection may be opened in one thread and used in another (the web server
    does that), but never by two threads at the same time: each request and each
    running review opens its own.
    """
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        _keep_private(Path(path))
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    # What is deleted is overwritten with zeros, not just marked as free: a deleted
    # project held the text of the files it sent, and must not survive in the file.
    conn.execute("PRAGMA secure_delete = ON")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def forget_deleted(conn: sqlite3.Connection) -> None:
    """After deleting something private: empty the write-ahead file, which still holds
    the pages as they were. Best effort: a review running elsewhere can keep it open,
    and then SQLite empties it at its next checkpoint."""
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.Error:
        pass


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        # A failed statement can already have rolled back: a second ROLLBACK would raise
        # and hide the error that matters.
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


class NewerDatabase(RuntimeError):
    """The database was written by a newer version of the app: it has migrations this
    one does not know, so this one would read and write a schema it does not understand."""


def unknown_migrations(conn: sqlite3.Connection) -> list[int]:
    """Applied versions this version of the app has no migration for."""
    known = {m.version for m in available_migrations()}
    try:
        applied = [row[0] for row in conn.execute("SELECT version FROM schema_migration")]
    except sqlite3.OperationalError:
        return []  # no table yet: a new database
    return sorted(version for version in applied if version not in known)


def written_by_newer_version(path: Path) -> bool:
    """Whether the database file has migrations this version does not know. Looked at
    without changing it, before the app opens it."""
    if not Path(path).exists():
        return False
    try:
        conn = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
        try:
            return bool(unknown_migrations(conn))
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        return False  # damaged or not a database: opening it will say so


class MigrationEdited(RuntimeError):
    """An already applied migration file was changed."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def rebuilds_tables(self) -> bool:
        """Starts with "-- rebuilds tables": it runs with foreign keys off, as SQLite asks."""
        return self.sql.lstrip().startswith("-- rebuilds tables")

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def available_migrations() -> list[Migration]:
    folder = resources.files("asamblea.engine") / "migrations"
    found: list[Migration] = []
    for entry in folder.iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if match:
            found.append(Migration(int(match[1]), match[2], entry.read_text(encoding="utf-8")))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(versions) != len(set(versions)):
        raise RuntimeError("Duplicate migration version")
    return found


def applied_migrations(conn: sqlite3.Connection) -> dict[int, str]:
    """Applied version -> checksum of the file when it was applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migration ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL,"
        " applied_at TEXT NOT NULL)"
    )
    return {row[0]: row[1] for row in conn.execute("SELECT version, checksum FROM schema_migration")}


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply pending migrations. Returns the names applied in this call."""
    done = applied_migrations(conn)
    if unknown_migrations(conn):
        raise NewerDatabase("The database comes from a newer version of Asamblea")
    applied: list[str] = []
    for migration in available_migrations():
        if migration.version in done:
            if done[migration.version] != migration.checksum:
                raise MigrationEdited(
                    f"Migration {migration.version:04d}_{migration.name} changed after being "
                    "applied. Restore it and put the change in a new migration."
                )
            continue
        # executescript() runs statements one by one; wrapping them in an explicit
        # BEGIN/COMMIT keeps each migration all-or-nothing.
        script = (
            "BEGIN IMMEDIATE;\n"
            f"{migration.sql}\n;"
            "INSERT INTO schema_migration (version, name, checksum, applied_at) VALUES "
            f"({migration.version}, '{migration.name}', '{migration.checksum}', '{utc_now()}');\n"
        )
        # Dropping a table with foreign keys on would delete the rows that point to it.
        # SQLite's way: switch them off (only outside a transaction), rebuild, then check.
        keys_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        if migration.rebuilds_tables:
            conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.executescript(script)
            broken = conn.execute("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise sqlite3.IntegrityError(f"Migration {migration.version:04d} broke foreign keys")
            conn.execute("COMMIT")
        except sqlite3.Error:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute(f"PRAGMA foreign_keys = {'ON' if keys_on else 'OFF'}")
        applied.append(f"{migration.version:04d}_{migration.name}")
    return applied
