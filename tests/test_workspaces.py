import pytest

from asamblea.engine import profiles, workspaces
from asamblea.engine.bootstrap import DEFAULT_WORKSPACE, initialise


def test_first_start_creates_default_workspace(db):
    assert [w.name for w in workspaces.list_workspaces(db)] == [DEFAULT_WORKSPACE]


def test_initialise_is_idempotent(db):
    report = initialise(db)
    assert report.migrations_applied == []
    assert len(workspaces.list_workspaces(db)) == 1


def test_project_packs_decide_visible_profiles(db):
    workspace = workspaces.list_workspaces(db)[0]
    project = workspaces.create_project(db, workspace.id, "Juego de baloncesto", packs=["games"])
    assert project.packs == ["games"]
    visible = {p.id for p in profiles.list_profiles(db, packs=project.packs)}
    assert "theme-fan" in visible and "warehouse-operator" not in visible


def test_unknown_pack_is_rejected(db):
    workspace = workspaces.list_workspaces(db)[0]
    with pytest.raises(ValueError):
        workspaces.create_project(db, workspace.id, "x", packs=["astronomy"])


def test_sample_folder_is_repointed_after_a_reinstall(db, tmp_path):
    from asamblea.engine.bootstrap import repoint_sample_folder, sample_project_folder

    sample = sample_project_folder()
    old = tmp_path / "old-venv" / "asamblea" / "catalog" / "sample_project"  # No longer exists.
    db.execute("UPDATE project_folder SET path = ?", (str(old),))
    repoint_sample_folder(db, sample)
    paths = {r["path"] for r in db.execute("SELECT path FROM project_folder")}
    assert paths == {str(sample)}


def test_sample_project_is_created_if_a_first_start_was_cut_short(tmp_path):
    from asamblea.engine.bootstrap import initialise
    from asamblea.engine.db import connect

    conn = connect(tmp_path / "x.db")
    initialise(conn)
    conn.execute("DELETE FROM project")  # As if the first start had stopped before it.
    initialise(conn)
    [project] = workspaces.list_projects(conn, workspaces.list_workspaces(conn)[0].id)
    assert project.name == "Proyecto de ejemplo" and project.default_connection_id
    conn.close()
