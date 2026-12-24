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
    assert "| Lectura a fondo | Sin cita que comprobar |" in result["markdown"]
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


# --- what the app works out without AI -------------------------------------------------


def test_hours_are_read_from_what_people_write():
    from asamblea.engine.effort import hours

    assert hours("2 horas") == 2
    assert hours("1,5 horas") == 1.5
    assert hours("0.5 h") == 0.5
    assert hours("45 min") == 0.75
    assert hours("1 hora y 30 minutos") == 1.5
    assert hours("media hora") == 0.5
    assert hours("2-3 horas") == 3  # A range counts by its higher figure.
    assert hours("2-3 h de servidor y 4-5 h de interfaz") == 8  # Each range, once.
    assert hours("1 a 2 horas y 30 min") == 2.5
    assert hours("") is None and hours("poco") is None  # No figure: never guessed.


def test_the_app_adds_up_the_hours_and_says_when_they_go_over(db, convene, scripted):
    reading = {"_top": {"plan": [{"step": "Uno", "effort": "2 h"}, {"step": "Dos", "effort": "1,5 horas"},
                                 {"step": "Tres", "effort": "ya veremos"}]}}
    amendment = {"new_text": "Avisar si fallan los cinco.", "effort": "1 hora"}
    provider = scripted({("deep_reading", None, None): reading,
                         ("statement", "qa", 1): {"amendment": amendment}})
    review_id = convene(deep_reading=True, assembly_after_reading=True, pause_between_rounds=False,
                        hours_available=4)
    state = ReviewRunner(db, provider).run(review_id)
    from asamblea.engine import effort

    work = effort.summary(state)
    assert (work["plan_hours"], work["amendment_hours"], work["total_hours"]) == (3.5, 1, 4.5)
    assert (work["available"], work["over_by"], work["without_figure"]) == (4, 0.5, 1)
    markdown = minutes.get_minutes(db, review_id)["markdown"]
    assert "4,5 h en total: 3,5 h del plan y 1 h de las enmiendas que entraron." in markdown
    assert "Se pasa 0,5 h de las 4 h disponibles" in markdown
    assert "Pasos o enmiendas sin cifra en horas, que no se cuentan: 1." in markdown
    # The reader is told the limit; the speakers, the sum so far.
    assert "the person has 4 hours in all" in provider.requests[0].prompt
    voting = [r for r in provider.requests if r.task == "statement" and r.round == 2]
    # While they vote the amendment is still pending: it counts towards the limit all the same.
    assert "3.5 h in all" in voting[0].prompt and "would add 1 h" in voting[0].prompt
    assert "0.5 h over" in voting[0].prompt


def test_the_citations_of_the_reading_are_checked(db, convene, scripted):
    findings = [
        {"item": 1, "text": "Reintenta cinco veces", "evidence": VERIFIED},
        {"item": 1, "text": "Reintenta sin fin",
         "evidence": [{"basis": "code", "path": "app.py", "line": 3, "quote": "retry_forever()"}]},
    ]
    provider = scripted({("deep_reading", None, None): {"_top": {"findings": findings}}})
    review_id = convene(deep_reading=True, assembly_after_reading=True, pause_between_rounds=False)
    state = ReviewRunner(db, provider).run(review_id)
    found, missing = state.findings[:2]
    assert [e.check_status for e in found.evidence] == ["verified"]
    assert [e.check_status for e in missing.evidence] == ["not_found"]
    # The speakers are told which citation the app could not find.
    first = next(r for r in provider.requests if r.task == "statement")
    assert "did NOT find its citation" in first.prompt and "found its citation" in first.prompt
    result = minutes.get_minutes(db, review_id)
    assert "| Lectura a fondo | Nadie lo contrastó; Cita no encontrada |" in result["markdown"]
    assert result["payload"]["citation_status"]["verified"] >= 1


def test_the_minutes_list_the_files_nothing_cites(db, convene, scripted, project_folder):
    (project_folder / "forgotten.py").write_text("LIMIT = 3\n", encoding="utf-8")
    findings = [{"item": 1, "text": "Reintenta cinco veces", "evidence": VERIFIED}]
    provider = scripted({("deep_reading", None, None): {"_top": {"findings": findings}}})
    review_id = convene(deep_reading=True)
    ReviewRunner(db, provider).run(review_id)
    minutes.keep_reading(db, review_id)
    result = minutes.get_minutes(db, review_id)
    assert "forgotten.py" in result["payload"]["uncited_files"]
    assert "app.py" not in result["payload"]["uncited_files"]
    assert "## Ficheros que nadie citó" in result["markdown"]


def test_without_any_citation_no_file_is_listed_as_uncited(db, convene, scripted):
    review_id = convene(deep_reading=True)
    ReviewRunner(db, scripted()).run(review_id)
    minutes.keep_reading(db, review_id)
    result = minutes.get_minutes(db, review_id)
    assert result["payload"]["uncited_files"] == []
    assert "Ficheros que nadie citó" not in result["markdown"]


def test_a_reading_that_only_rewords_the_decision_does_not_amend_it(db, convene, scripted):
    decision = "Usamos SQLite y no PostgreSQL"
    provider = scripted({("deep_reading", None, None): {"proposal": "usamos SQLite  y no PostgreSQL."}})
    review_id = convene(
        deep_reading=True, assembly_after_reading=True, review_type="validate_decision",
        agenda=[AgendaItemInput(title="Base de datos", description=decision)],
    )
    state = ReviewRunner(db, provider).run(review_id)
    item_id = state.items[0].id
    # The decision stays the text on the table, and voted as it is it holds as taken.
    assert state.proposals[item_id] == decision
    assert moderator.decision_verdict(state, item_id, "agreement") == "holds"
    assert "word for word" in provider.requests[0].prompt


def test_a_reading_short_of_an_item_is_asked_for_again_not_thrown_away(db, convene, scripted):
    class Short(scripted):
        def complete(self, request):
            result = super().complete(request)
            first = len([r for r in self.requests if r.task == "deep_reading"]) == 1
            if request.task == "deep_reading" and first:
                import json
                body = json.loads(result.text)
                body["items"] = body["items"][:1]
                return result.model_copy(update={"text": json.dumps(body)})
            return result

    provider = Short()
    agenda = [AgendaItemInput(title="Reintentos"), AgendaItemInput(title="Avisos")]
    state = ReviewRunner(db, provider).run(convene(deep_reading=True, agenda=agenda))
    assert state.status == "awaiting_person" and len(state.proposals) == 2
    assert [r.task for r in provider.requests] == ["deep_reading", "deep_reading"]
    assert "No proposal for agenda items [2]" in provider.requests[1].prompt


def test_the_minutes_say_which_ticked_files_did_not_fit(db, convene, scripted):
    review_id = convene(deep_reading=True)
    ReviewRunner(db, scripted()).run(review_id)
    db.execute("UPDATE review SET context_left_out = ? WHERE id = ?", ('["big.sql"]', review_id))
    minutes.keep_reading(db, review_id)
    result = minutes.get_minutes(db, review_id)
    assert "No cabían y no se enviaron 1: big.sql. Nadie los leyó." in result["markdown"]
    assert "left_out" in [item["kind"] for item in result["attention"]]


def test_adjourning_before_the_reading_is_decided_does_not_run_the_assembly(db, convene):
    import pytest

    # The reading has not come yet (it failed, say): there is no debate to adjourn, and
    # adjourning must not start one the person never chose.
    review_id = convene(deep_reading=True)
    with pytest.raises(reviews.ReviewStateError):
        reviews.adjourn(db, review_id)
    assert load_review(db, review_id).rounds_allowed == 0
