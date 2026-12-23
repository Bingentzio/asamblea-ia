import pytest

from asamblea.engine import profiles, teams, workspaces
from asamblea.engine.teams import TeamError


@pytest.fixture
def workspace_id(db):
    return workspaces.list_workspaces(db)[0].id


def test_a_team_keeps_its_members_in_order(db, workspace_id):
    team = teams.save_team(db, workspace_id, "Revisión técnica", ["security", "senior-developer", "qa"])
    assert team.profile_ids == ["security", "senior-developer", "qa"]
    assert [t.name for t in teams.list_teams(db, workspace_id)] == ["Revisión técnica"]
    again = teams.save_team(db, workspace_id, "Técnica", ["qa"], team_id=team.id)
    assert (again.name, again.profile_ids) == ("Técnica", ["qa"])


def test_a_changed_built_in_profile_is_convened_as_its_copy(db, workspace_id):
    team = teams.save_team(db, workspace_id, "Producto", ["qa", "end-user"])
    copy = profiles.set_model(db, "qa", "haiku")
    assert teams.get_team(db, team.id).profile_ids == [copy.id, "end-user"]


def test_a_team_needs_a_name_known_profiles_and_at_most_eight(db, workspace_id):
    with pytest.raises(TeamError, match="name_required"):
        teams.save_team(db, workspace_id, " ", ["qa"])
    with pytest.raises(TeamError, match="empty"):
        teams.save_team(db, workspace_id, "Nadie", [])
    with pytest.raises(TeamError, match="profile_missing"):
        teams.save_team(db, workspace_id, "Fantasmas", ["nobody"])
    with pytest.raises(TeamError, match="size"):
        teams.save_team(db, workspace_id, "Repetidos", ["qa", "qa"])
    teams.save_team(db, workspace_id, "Uno", ["qa"])
    with pytest.raises(TeamError, match="name_taken"):
        teams.save_team(db, workspace_id, "uno", ["qa"])


def test_removing_a_team_keeps_the_profiles(db, workspace_id):
    team = teams.save_team(db, workspace_id, "Uno", ["qa"])
    teams.delete_team(db, team.id)
    assert teams.list_teams(db, workspace_id) == []
    assert profiles.get_profile(db, "qa")


def test_a_project_uses_some_teams_and_one_is_its_usual(db, project):
    ws = project.workspace_id
    tech = teams.save_team(db, ws, "Técnico", ["senior-developer", "security"])
    users = teams.save_team(db, ws, "Usuarios", ["end-user"])
    assert teams.project_teams(db, project.id).teams == []
    chosen = teams.set_project_teams(db, project.id, [users.id, tech.id], usual_team_id=tech.id)
    assert [t.name for t in chosen.teams] == ["Técnico", "Usuarios"] and chosen.usual_team_id == tech.id
    # The usual one must be one of the chosen; a team that does not exist is refused.
    with pytest.raises(TeamError):
        teams.set_project_teams(db, project.id, [users.id], usual_team_id=tech.id)
    with pytest.raises(TeamError):
        teams.set_project_teams(db, project.id, [999])
    # Participantes says where each team is used; deleting a team takes it out of the project.
    assert next(t for t in teams.list_teams(db, ws) if t.id == tech.id).projects == ["Pruebas"]
    teams.delete_team(db, tech.id)
    left = teams.project_teams(db, project.id)
    assert [t.name for t in left.teams] == ["Usuarios"] and left.usual_team_id is None
