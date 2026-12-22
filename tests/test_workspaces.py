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
