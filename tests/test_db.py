import sqlite3

import pytest

from asamblea.engine import db as db_module
from asamblea.engine.db import (
    Migration,
    MigrationEdited,
    available_migrations,
    connect,
    migrate,
    transaction,
)


def test_migrations_apply_once(tmp_path):
    conn = connect(tmp_path / "a.db")
    first = migrate(conn)
    assert first == [f"{m.version:04d}_{m.name}" for m in available_migrations()]
    assert migrate(conn) == []
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"workspace", "project", "profile", "tag", "connection"} <= tables


def test_migration_versions_are_consecutive():
    versions = [m.version for m in available_migrations()]
    assert versions == list(range(1, len(versions) + 1))


def test_transaction_rolls_back_on_error(db):
    with pytest.raises(sqlite3.IntegrityError):
        with transaction(db):
            db.execute("INSERT INTO workspace (name, created_at) VALUES ('Trabajo', 'x')")
            db.execute("INSERT INTO workspace (name, created_at) VALUES ('Trabajo', 'x')")
    assert db.execute("SELECT COUNT(*) FROM workspace WHERE name = 'Trabajo'").fetchone()[0] == 0


def test_foreign_keys_are_enforced(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO project (workspace_id, name, created_at) VALUES (999, 'x', 'x')")


def test_editing_an_applied_migration_is_refused(tmp_path, monkeypatch):
    conn = connect(tmp_path / "a.db")
    migrate(conn)
    original = available_migrations()
    edited = [Migration(m.version, m.name, m.sql + "\n-- changed") for m in original]
    monkeypatch.setattr(db_module, "available_migrations", lambda: edited)
    with pytest.raises(MigrationEdited):
        migrate(conn)


def test_a_failed_transaction_keeps_the_error_that_caused_it(tmp_path):
    import sqlite3

    import pytest

    from asamblea.engine.db import connect, transaction

    conn = connect(tmp_path / "t.db")
    conn.execute("CREATE TABLE t (x INTEGER PRIMARY KEY)")
    with pytest.raises(KeyError), transaction(conn):
        conn.execute("INSERT INTO t VALUES (1)")
        conn.execute("ROLLBACK")  # as SQLite itself does after some errors
        raise KeyError("the real error")
    assert conn.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0
    with pytest.raises(sqlite3.IntegrityError), transaction(conn):
        conn.execute("INSERT INTO t VALUES (1)")
        conn.execute("INSERT INTO t VALUES (1)")
    assert not conn.in_transaction
