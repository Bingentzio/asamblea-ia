import pytest

from asamblea.engine import profiles, reviews
from asamblea.engine.reviews import AgendaItemInput, ConveneError, estimate_calls, quorum_warnings
from asamblea.engine.state import load_review


def test_estimate_matches_the_spec():
    # 5 reports + 1 proposal + 10 statements + 1 minutes.
    assert estimate_calls(5, 2, "code_review") == 17
    # Validating a decision: the decision is the proposal, but the secretary still lists the findings.
    assert estimate_calls(5, 2, "validate_decision") == 17


def test_quorum_warns_about_missing_viewpoints(db):
    speakers = [profiles.get_profile(db, pid) for pid in ("senior-developer", "ux-designer")]
    assert quorum_warnings("code_review", speakers) == ["security", "testing"]
    speakers.append(profiles.get_profile(db, "security"))
    speakers.append(profiles.get_profile(db, "qa"))
    assert quorum_warnings("code_review", speakers) == []


def test_convene_freezes_context_and_profiles(db, convene):
    review_id = convene(included_paths=["app.py"])
    state = load_review(db, review_id)
    assert list(state.files) == ["app.py"]
    assert [p.id for p in state.speakers] == ["senior-developer", "security", "qa"]
    assert [i.position for i in state.items] == [1]
    assert state.status == "convened"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"agenda": []}, "agenda_size"),
        ({"agenda": [AgendaItemInput(title=str(n)) for n in range(4)]}, "agenda_size"),
        ({"speaker_ids": ["qa"]}, "speaker_count"),
        ({"speaker_ids": ["qa", "qa"]}, "duplicate_speaker"),
        ({"rounds": 0}, "round_count"),
        ({"review_type": "validate_decision"}, "decision_missing"),
    ],
)
def test_convene_rules(convene, overrides, code):
    with pytest.raises(ConveneError) as error:
        convene(**overrides)
    assert error.value.code == code


def test_floor_only_between_rounds(db, convene):
    review_id = convene()
    with pytest.raises(reviews.ReviewStateError):
        reviews.ask_for_the_floor(db, review_id, "dato")


def test_missing_folder_gives_a_clear_error(db, convene, project_folder):
    import shutil

    shutil.rmtree(project_folder)
    with pytest.raises(ConveneError) as error:
        convene()
    assert error.value.code == "folder_missing"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [({"connection_id": 999}, "connection_missing"), ({"speaker_ids": ["qa", "nobody"]}, "profile_missing")],
)
def test_unknown_connection_or_profile(convene, overrides, code):
    with pytest.raises(ConveneError) as error:
        convene(**overrides)
    assert error.value.code == code


def test_only_what_fits_is_sent_and_stored(db, convene, project_folder, monkeypatch):
    from asamblea.engine import context

    (project_folder / "big.py").write_text("x = 1\n" * 30_000, newline="\n")  # 180 000 characters.
    preview = reviews.context_preview(db, load_review(db, convene()).project_id)
    assert preview.left_out == ["big.py"]
    assert [f.path for f in preview.included] == ["DECISIONS.md", "app.py"]
    state = load_review(db, convene())
    assert list(state.files) == ["DECISIONS.md", "app.py"]
    assert state.context_left_out == ["big.py"]
    assert context.MAX_CONTEXT_CHARS == 120_000
