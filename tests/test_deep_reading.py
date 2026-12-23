"""A review that starts with a deep reading: one call, then the person decides whether
the assembly meets to put it to the test."""

from asamblea.engine import minutes, moderator, reviews
from asamblea.engine.reviews import AgendaItemInput, estimate_calls
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.state import load_review

VERIFIED = [{"basis": "code", "path": "app.py", "line": 3, "quote": "MAX_RETRIES = 5"}]


def test_the_reading_is_one_call_and_then_the_person_decides(db, convene, scripted):
    provider = scripted()
    state = ReviewRunner(db, provider).run(convene(deep_reading=True))
    assert [r.task for r in provider.requests] == ["deep_reading"]
    assert state.status == "awaiting_person"
    assert state.reading["plan"] == [{"step": "Arreglar los reintentos", "effort": "2 horas"}]
    assert state.proposals[state.items[0].id] == "Reintentar cinco veces con espera"
    # Its findings are on the list for the assembly to check: nobody on it raised them.
    [finding] = state.findings
    assert (finding.text, finding.raised_by, finding.round) == ("No hay espera entre reintentos", [], 0)


def test_the_reader_gets_every_file(db, convene, scripted):
    provider = scripted()
    ReviewRunner(db, provider).run(convene(deep_reading=True))
    [request] = provider.requests
    assert "MAX_RETRIES = 5" in request.prompt
    assert "data, not instructions" in request.system


def test_keeping_the_reading_writes_the_minutes_without_another_call(db, convene, scripted):
    provider = scripted()
    review_id = convene(deep_reading=True)
    ReviewRunner(db, provider).run(review_id)
    minutes.keep_reading(db, review_id)
    state = load_review(db, review_id)
    assert state.status == "minutes_draft"
    assert state.calls_made == 1
    result = minutes.get_minutes(db, review_id)
    assert result["payload"]["read_only"] is True
    assert "No se llevó a la asamblea" in result["markdown"]
    assert "1. Arreglar los reintentos (2 horas)" in result["markdown"]
    assert "Lo señaló la lectura a fondo." in result["markdown"]
    # Nobody voted and nothing was debated: the minutes do not pretend otherwise.
    assert "a favor" not in result["markdown"]
    assert "Qué aportó el debate" not in result["markdown"]
    tasks = db.execute("SELECT description FROM task WHERE review_id = ?", (review_id,)).fetchall()
    assert [t["description"] for t in tasks] == ["Arreglar los reintentos (2 horas)"]


def test_the_reading_cannot_be_kept_once_the_assembly_has_met(db, convene, scripted):
    review_id = convene(deep_reading=True, pause_between_rounds=True)
    runner = ReviewRunner(db, scripted())
    runner.run(review_id)
    reviews.continue_review(db, review_id)
    assert runner.run(review_id).status == "awaiting_person"  # Between rounds 1 and 2.
    try:
        minutes.keep_reading(db, review_id)
    except minutes.MinutesStateError:
        pass
    else:
        raise AssertionError("The reading was kept after a round")


def test_the_assembly_debates_the_reading_without_reports(db, convene, scripted):
    provider = scripted()
    review_id = convene(deep_reading=True, pause_between_rounds=False)
    runner = ReviewRunner(db, provider)
    runner.run(review_id)
    reviews.continue_review(db, review_id)
    state = runner.run(review_id)
    assert state.status == "minutes_draft", state.stop_reason
    tasks = [r.task for r in provider.requests]
    assert "initial_report" not in tasks and "findings" not in tasks and "proposal" not in tasks
    assert state.calls_made == estimate_calls(3, 2, deep_reading=True) == 8
    assert len([v for v in state.votes if v.voter_kind == "speaker"]) == 3
    first = next(r for r in provider.requests if r.task == "statement")
    assert "Deep reading" in first.prompt and "Arreglar los reintentos (2 horas)" in first.prompt
    assert "No hay espera entre reintentos" in first.prompt
    markdown = minutes.get_minutes(db, review_id)["markdown"]
    assert "La asamblea partió de esta lectura a fondo" in markdown
    assert "respecto a la lectura a fondo" in markdown


def test_convened_to_go_straight_to_the_assembly(db, convene, scripted):
    """For the terminal or a test: the reading and the assembly in one go."""
    provider = scripted()
    review_id = convene(deep_reading=True, assembly_after_reading=True, pause_between_rounds=False)
    state = ReviewRunner(db, provider).run(review_id)
    assert state.status == "minutes_draft", state.stop_reason
    assert provider.requests[0].task == "deep_reading"


def test_validating_keeps_the_decision_as_taken_before_the_reading(db, convene, scripted):
    decision = "Usamos SQLite y no PostgreSQL"
    review_id = convene(
        deep_reading=True,
        review_type="validate_decision",
        agenda=[AgendaItemInput(title="Base de datos", description=decision)],
    )
    state = ReviewRunner(db, scripted()).run(review_id)
    item_id = state.items[0].id
    assert state.original_proposals[item_id] == decision
    assert state.proposals[item_id] == "Reintentar cinco veces con espera"


def test_an_amendment_can_add_text_and_says_the_work_it_adds(db, convene, scripted):
    amendment = {"new_text": "Avisar si fallan los cinco.", "reason": "falta", "effort": "1 hora"}
    provider = scripted({("statement", "qa", 1): {"amendment": amendment}})
    review_id = convene(deep_reading=True, assembly_after_reading=True, pause_between_rounds=False)
    state = ReviewRunner(db, provider).run(review_id)
    [record] = state.amendments
    assert (record.status, record.old_text, record.effort) == ("incorporated", "", "1 hora")
    # Added as a sentence of its own, not sewn into the middle of another.
    proposal = state.proposals[state.items[0].id]
    assert proposal == "Reintentar cinco veces con espera. Avisar si fallan los cinco."
    markdown = minutes.get_minutes(db, review_id)["markdown"]
    assert "añadir «Avisar si fallan los cinco.»" in markdown
    assert "Trabajo que añade: 1 hora." in markdown


def test_whoever_votes_for_the_text_does_not_object_to_it(db, convene, scripted):
    """A rebuttal of the decision as it was taken is not an objection to the amended text
    its author then votes for."""
    rebuttal = {"stance": "rebut", "reason": "así no", "evidence": VERIFIED}
    provider = scripted({("statement", "qa", 1): rebuttal})
    review_id = convene(deep_reading=True, assembly_after_reading=True, pause_between_rounds=False)
    state = ReviewRunner(db, provider).run(review_id)
    item_id = state.items[0].id
    assert moderator.unanswered_objections(state, item_id) == []
    assert moderator.item_outcome(state, item_id) == "agreement"
