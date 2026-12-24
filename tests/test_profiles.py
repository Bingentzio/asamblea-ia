import pytest

from asamblea.engine import profiles
from asamblea.engine.profiles import (
    BuiltinProfileReadOnly,
    ProfileData,
    load_builtin_profiles,
    sync_builtin_profiles,
)
from asamblea.engine.tags import load_fixed_tags

EXPECTED_BUILTINS = {
    "senior-developer", "future-maintainer",
    "tech-lead", "architect",
    "product-manager", "ux-designer", "end-user", "alternatives",
    "security", "qa", "operations", "data-privacy", "support",
    "costs", "devils-advocate",
    "warehouse-manager", "warehouse-operator",
    "genre-player", "game-designer", "theme-fan", "mobile-developer",
    "accessibility", "database", "technical-writer",
}


def test_builtin_catalogue_is_complete():
    assert {p.id for p in load_builtin_profiles()} == EXPECTED_BUILTINS


def test_builtin_profiles_have_a_first_name_and_a_short_role():
    builtins = load_builtin_profiles()
    names = [p.name for p in builtins]
    assert len(set(names)) == len(names), "two built-in profiles share a first name"
    for profile in builtins:
        # Under the face in the room and when convening: two short lines at most.
        assert profile.title and len(profile.title) <= 24, profile.id
        assert profile.label == f"{profile.name} ({profile.title})"


def test_short_role_is_stored_and_kept_by_a_copy(db):
    assert profiles.get_profile(db, "security").title == "Analista de seguridad"
    copy = profiles.duplicate_profile(db, "security", name="Edurne prudente")
    assert copy.title == "Analista de seguridad" and copy.label == "Edurne prudente (Analista de seguridad)"


def test_builtin_profiles_only_use_fixed_tags():
    fixed = {t.slug for t in load_fixed_tags()}
    for profile in load_builtin_profiles():
        assert profile.tags, profile.id
        assert set(profile.tags) <= fixed, profile.id


def test_builtin_profiles_say_what_they_review():
    # What sets profiles apart is their review list, not their title.
    for profile in load_builtin_profiles():
        assert len(profile.review_focus) >= 3, profile.id
        assert profile.concerns, profile.id


def test_pack_profiles_belong_to_their_category():
    for profile in load_builtin_profiles():
        if profile.pack:
            assert profile.category == profile.pack, profile.id


def test_packs_filter_the_catalogue(db):
    core = {p.id for p in profiles.list_profiles(db, packs=[])}
    games = {p.id for p in profiles.list_profiles(db, packs=["games"])}
    assert "devils-advocate" in core and "game-designer" not in core
    assert "game-designer" in games and "warehouse-manager" not in games
    assert len(profiles.list_profiles(db)) == len(EXPECTED_BUILTINS)


def test_builtin_profiles_are_read_only(db):
    data = ProfileData(name="Otro nombre")
    with pytest.raises(BuiltinProfileReadOnly):
        profiles.update_profile(db, "tech-lead", data)
    with pytest.raises(BuiltinProfileReadOnly):
        profiles.delete_profile(db, "tech-lead")


def test_duplicate_is_editable_and_survives_updates(db):
    copy = profiles.duplicate_profile(db, "tech-lead", name="Tech lead lanzado")
    assert not copy.is_builtin and copy.source_profile_id == "tech-lead"
    assert copy.face_seed == "tech-lead"

    edited = profiles.update_profile(
        db, copy.id, ProfileData(**{**copy.model_dump(include=set(ProfileData.model_fields)),
                                    "stubbornness": "low"})
    )
    assert edited.stubbornness == "low"

    # Loading the built-in files again (an app update) never touches the copy.
    sync_builtin_profiles(db, load_builtin_profiles())
    assert profiles.get_profile(db, copy.id) == edited


def test_create_profile_from_form(db):
    profile = profiles.create_profile(
        db, ProfileData(name="Responsable de facturación", tags=["Facturación", "Costes"])
    )
    assert profile.id.startswith("custom-")
    assert profile.tags == ["cost", "facturacion"]


def test_profile_removed_from_files_is_retired(db):
    remaining = [p for p in load_builtin_profiles() if p.id != "qa"]
    sync_builtin_profiles(db, remaining)
    assert "qa" not in {p.id for p in profiles.list_profiles(db)}
    assert profiles.get_profile(db, "qa").is_retired


def test_yaml_rejects_unknown_fields():
    with pytest.raises(ValueError):
        ProfileData.model_validate({"name": "x", "salary": 1})


def test_listing_profiles_takes_two_queries(db):
    queries = []
    db.set_trace_callback(queries.append)
    found = profiles.list_profiles(db)
    db.set_trace_callback(None)
    assert len(found) == len(EXPECTED_BUILTINS) and all(p.tags for p in found)
    assert len(queries) == 2


def test_changing_the_model_of_a_builtin_profile_makes_one_copy_that_replaces_it(db):
    copy = profiles.set_model(db, "qa", "haiku")
    assert not copy.is_builtin and copy.source_profile_id == "qa" and copy.model == "haiku"
    assert profiles.get_profile(db, "qa").model == "sonnet"  # The built-in one never changes.
    # A second change goes to the same copy, and the catalogue shows it once.
    again = profiles.set_model(db, "qa", "opus")
    assert again.id == copy.id and again.model == "opus"
    listed = [p.id for p in profiles.list_profiles(db) if p.name == copy.name]
    assert listed == [copy.id]


def test_only_claude_models_can_be_set(db):
    with pytest.raises(ValueError):
        profiles.set_model(db, "qa", "gpt-5")


def test_a_profile_file_goes_out_and_comes_back_the_same(db):
    original = profiles.get_profile(db, "qa")
    text = profiles.export_yaml(original)
    assert "name: Amaia" in text and "model: sonnet" in text and "is_builtin" not in text
    again = profiles.import_yaml(db, text)
    assert not again.is_builtin and again.id != "qa"
    same = ("name", "title", "role", "category", "tags", "concerns", "review_focus", "stubbornness", "model")
    assert {f: getattr(again, f) for f in same} == {f: getattr(original, f) for f in same}
    assert again.face_seed == original.face_seed  # Same face.


@pytest.mark.parametrize("text", ["- a list", "name: [unclosed", "name: Ane\nsalary: 3", "role: sin nombre"])
def test_a_file_that_is_not_a_profile_is_refused(db, text):
    with pytest.raises(profiles.InvalidProfileFile):
        profiles.import_yaml(db, text)


def test_every_builtin_profile_says_how_its_face_is_drawn(db):
    assert all(p.face_style in ("feminine", "masculine") for p in load_builtin_profiles())
    assert profiles.get_profile(db, "qa").face_style == "feminine"
    copy = profiles.duplicate_profile(db, "qa")
    assert copy.face_style == "feminine"  # A copy keeps the same face.


def test_builtin_profiles_read_different_things():
    by_id = {p.id: p for p in load_builtin_profiles()}
    assert by_id["senior-developer"].reads == ["all"]
    assert by_id["architect"].reads == ["structure", "docs"]
    assert by_id["ux-designer"].reads == ["frontend", "docs"]
    assert by_id["end-user"].reads == []
    assert by_id["security"].web and by_id["alternatives"].web
    assert not by_id["end-user"].web
    # Each one that searches says what for, from its own viewpoint.
    searching = [p for p in by_id.values() if p.web]
    assert all(p.web_focus for p in searching)
    assert len({p.web_focus for p in searching}) == len(searching)
    # Each one comes to answer a question of its own.
    assignments = [p.assignment for p in by_id.values()]
    assert all(assignments) and len(set(assignments)) == len(assignments)
    # And each has something of its own it does not accept: a reason to vote against.
    red_lines = [p.red_line for p in by_id.values()]
    assert all(red_lines) and len(set(red_lines)) == len(red_lines)
    # Two read everything, with different models and assignments: what one misses the other may see.
    deep = [p for p in by_id.values() if "all" in p.reads]
    assert {p.id for p in deep} == {"senior-developer", "qa"} and len({p.model for p in deep}) == 2
    # Two profiles that read exactly the same, with the same model, would find the same.
    seen = {}
    for p in by_id.values():
        if p.reads and not p.pack:
            key = (tuple(p.reads), p.web_focus, p.model)
            assert key not in seen, f"{p.id} reads like {seen[key]}"
            seen[key] = p.id


def test_old_exported_profiles_still_say_what_they_read():
    from asamblea.engine.profiles import Profile

    base = {"id": "x", "name": "X", "role": "r", "category": "general", "face_seed": "x"}
    assert Profile(**base, reads="code").reads == ["all"]
    assert Profile(**base, reads="structure").reads == ["structure", "docs"]
    assert Profile(**base, reads="question").reads == []


def test_a_model_name_is_only_letters_digits_and_a_few_signs(db):
    # It ends up in a command line: nothing that a shell could read as something else.
    for name in ("claude-x & calc", "claude-x --dangerous", 'claude-"x"'):
        with pytest.raises(ValueError):
            profiles.set_model(db, "qa", name)
    assert profiles.set_model(db, "qa", "claude-opus-4-1[1m]").model == "claude-opus-4-1[1m]"
