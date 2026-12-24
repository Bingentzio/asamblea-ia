"""Archiving hides and keeps; deleting is for tests, drafts and whole projects."""

import sqlite3

import pytest

from asamblea.engine import minutes, reviews, workspaces
from asamblea.engine.runner import ReviewRunner


@pytest.fixture
def approved(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    minutes.approve(db, review_id)
    return review_id


def _count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_archiving_hides_and_keeps(db, project, convene):
    review_id = convene()
    reviews.archive_review(db, review_id)
    [listed] = reviews.list_reviews(db, project.id)
    assert listed.archived
    reviews.archive_review(db, review_id, archived=False)
    assert not reviews.list_reviews(db, project.id)[0].archived

    assert workspaces.archive_project(db, project.id).archived
    assert workspaces.get_project(db, project.id).archived
    assert not workspaces.archive_project(db, project.id, archived=False).archived


def test_a_review_without_approved_minutes_can_be_deleted(db, project, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)  # Minutes in draft, tasks, calls...
    reviews.delete_review(db, review_id)
    assert reviews.list_reviews(db, project.id) == []
    assert _count(db, "call_log") == _count(db, "minutes") == _count(db, "task") == 0


def test_approved_minutes_are_archived_not_deleted(db, approved):
    with pytest.raises(reviews.ReviewStateError):
        reviews.delete_review(db, approved)
    # Not even by going around the engine.
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM minutes WHERE review_id = ?", (approved,))


def test_a_whole_project_goes_only_with_its_exact_name(db, project, approved, project_folder, convene):
    other = workspaces.create_project(db, project.workspace_id, "Otro", folders=[project_folder])
    kept = convene(project_id=other.id)
    ReviewRunner(db).run(kept)
    minutes.approve(db, kept)

    with pytest.raises(workspaces.ProjectNameMismatch):
        workspaces.delete_project(db, project.id, "pruebas")
    workspaces.delete_project(db, project.id, " Pruebas ")
    with pytest.raises(LookupError):
        workspaces.get_project(db, project.id)
    assert [r["id"] for r in db.execute("SELECT id FROM review")] == [kept]
    assert _count(db, "minutes") == 1 and _count(db, "deletion_permit") == 0
    # The folders it read are untouched.
    assert (project_folder / "app.py").is_file()
    # The exception was only for that project: the other approved minutes stay protected.
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM minutes WHERE review_id = ?", (kept,))


def test_a_deleted_project_leaves_no_text_in_the_database_file(tmp_path):
    from asamblea.engine.bootstrap import open_database

    path = tmp_path / "data" / "asamblea.db"
    conn, _ = open_database(path)
    workspace = workspaces.list_workspaces(conn)[0]
    secret = "texto-que-solo-estaba-en-el-proyecto-borrado " * 200  # several pages of it
    project = workspaces.create_project(conn, workspace.id, "Borrable", context=secret)
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert b"texto-que-solo-estaba" in path.read_bytes()

    workspaces.delete_project(conn, project.id, "Borrable")
    conn.close()
    left = b"".join(p.read_bytes() for p in path.parent.iterdir())
    assert b"texto-que-solo-estaba" not in left
