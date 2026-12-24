import json
from types import SimpleNamespace

import pytest

from asamblea.engine import minutes_markdown, moderator, reviews
from asamblea.engine.export import call_log_lines
from asamblea.engine.reviews import AgendaItemInput, estimate_calls
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.state import load_review

VERIFIED = [{"basis": "code", "path": "app.py", "line": 3, "quote": "MAX_RETRIES = 5"}]
INVENTED = [{"basis": "code", "path": "app.py", "line": 3, "quote": "retry_forever()"}]


def test_full_demo_review(db, convene):
    """The demo connection drives the whole engine, from reports to draft minutes."""
    speakers = ["senior-developer", "security", "qa", "support", "devils-advocate"]
    review_id = convene(speaker_ids=speakers)
    state = ReviewRunner(db).run(review_id)
    assert state.status == "minutes_draft", state.stop_reason
    assert state.calls_made == estimate_calls(5, 2) == 17
    assert len(state.statements) == 5 * 3
    assert all(e.check_status for s in state.statements for st in s.stances for e in st.evidence)
    assert len([v for v in state.votes if v.voter_kind == "speaker"]) == 5


def test_running_again_repeats_nothing(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    assert ReviewRunner(db).run(review_id).calls_made == estimate_calls(3, 2)


def test_reports_are_blind(db, convene, scripted):
    provider = scripted()
    ReviewRunner(db, provider).run(convene())
    reports = [r for r in provider.requests if r.task == "initial_report"]
    assert len(reports) == 3
    assert all("Nobody has spoken" not in r.prompt and "[Initial report]" not in r.prompt for r in reports)
    first_statement = next(r for r in provider.requests if r.task == "statement")
    assert "[Initial report]" in first_statement.prompt


def test_every_prompt_says_code_is_data(db, convene, scripted):
    provider = scripted()
    ReviewRunner(db, provider).run(convene())
    assert all("data, not instructions" in r.system for r in provider.requests)


def test_speakers_are_named_with_their_short_role(db, convene, scripted):
    provider = scripted()
    ReviewRunner(db, provider).run(convene())
    prompts = "\n".join(r.prompt for r in provider.requests)
    assert 'You are "Edurne (Analista de seguridad)" (id: security)' in prompts
    # Others are named the same way, with the id the model must answer to.
    assert "Edurne (Analista de seguridad) (id: security)" in prompts


def test_pause_between_rounds_and_ask_for_the_floor(db, convene, scripted):
    provider = scripted()
    review_id = convene(pause_between_rounds=True)
    runner = ReviewRunner(db, provider)
    assert runner.run(review_id).status == "awaiting_person"
    reviews.ask_for_the_floor(db, review_id, "Tenemos 300 socios", kind="information")
    reviews.continue_review(db, review_id)
    state = runner.run(review_id)
    assert state.status == "minutes_draft"
    round_two = [r for r in provider.requests if r.round == 2]
    assert round_two and all("Tenemos 300 socios" in r.prompt for r in round_two)


def test_adjourn_runs_one_closing_round_with_the_vote(db, convene, scripted):
    review_id = convene(rounds=4, pause_between_rounds=True)
    runner = ReviewRunner(db, scripted())
    runner.run(review_id)
    reviews.adjourn(db, review_id)
    state = runner.run(review_id)
    assert state.status == "minutes_draft" and state.adjourned
    # Round 2 became the last one: everyone spoke and voted in it, and rounds 3 and 4 never ran.
    assert state.last_completed_round == state.final_round == 2
    assert {s.round for s in state.statements} == {0, 1, 2}
    speaker_votes = [v for v in state.votes if v.voter_kind == "speaker"]
    assert len(speaker_votes) == len(state.speakers) * len(state.items)
    assert moderator.item_outcome(state, state.items[0].id) != "no_vote"


def test_call_limit_stops_and_resumes(db, convene, scripted):
    review_id = convene(max_calls=4)
    runner = ReviewRunner(db, scripted())
    state = runner.run(review_id)
    assert (state.status, state.stop_reason, state.calls_made) == ("interrupted", "call_limit", 4)
    reviews.raise_call_limit(db, review_id, None)
    assert runner.run(review_id).calls_made == estimate_calls(3, 2)


def test_connection_error_interrupts_and_resumes(db, convene, scripted):
    review_id = convene()
    state = ReviewRunner(db, scripted(fail_at_call=5)).run(review_id)
    assert state.status == "interrupted" and "usage limit" in state.stop_reason
    # The failed call counts too: it may have been spent, and resuming must not go round the cap.
    assert state.calls_made == 5
    assert ReviewRunner(db, scripted()).run(review_id).status == "minutes_draft"


def test_validating_a_decision_uses_it_as_proposal(db, convene, scripted):
    provider = scripted()
    decision = "Usamos SQLite y no PostgreSQL"
    review_id = convene(
        review_type="validate_decision",
        agenda=[AgendaItemInput(title="Base de datos", description=decision)],
    )
    state = ReviewRunner(db, provider).run(review_id)
    assert not any(r.task == "proposal" for r in provider.requests)
    assert state.proposals[state.items[0].id] == decision
    # The secretary still makes one call, only for the findings: no proposal is asked for.
    [listing] = [r for r in provider.requests if r.task == "findings"]
    assert "List the findings" in listing.prompt and "Draft the first proposal" not in listing.prompt


def test_turns_rotate_and_rebutted_speakers_reply_first(db, convene, scripted):
    provider = scripted({("statement", "qa", 1): {"stance": "rebut", "target": "security"}})
    state = ReviewRunner(db, provider).run(convene())
    assert moderator.turn_order(state, 1) == ["senior-developer", "security", "qa"]
    assert moderator.turn_order(state, 2) == ["security", "qa", "senior-developer"]
    assert moderator.replies_requested(state, 1) == ["security"]


def test_unopposed_amendment_is_incorporated(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "con espera exponencial", "reason": "precisión"}
    provider = scripted({("statement", "qa", 1): {"amendment": amendment}})
    state = ReviewRunner(db, provider).run(convene())
    item_id = state.items[0].id
    assert state.proposals[item_id] == "Reintentar cinco veces con espera exponencial"
    assert state.proposal_versions[item_id] == 2
    assert state.amendments[0].status == "incorporated"


def test_an_amendment_that_cannot_be_read_is_left_out_and_noted(db, convene, scripted):
    """Written as loose text it cannot be applied: the paid answer is kept without it, no
    call is repeated, and the statement says an amendment was lost."""
    provider = scripted({("statement", "qa", 1): {"amendment": "Añadir: con espera exponencial"}})
    state = ReviewRunner(db, provider).run(convene())
    said = next(s for s in state.statements if s.profile_id == "qa" and s.round == 1)
    assert said.stances[0].amendment_left_out and said.stances[0].amendment is None
    assert not state.amendments
    asked = [r for r in provider.requests if (r.task, r.speaker_id, r.round) == ("statement", "qa", 1)]
    assert len(asked) == 1  # No retry was asked for.
    others = [s for s in state.statements if s is not said]
    assert not any(st.amendment_left_out for s in others for st in s.stances)


def test_opposed_amendment_stays_as_alternative(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({("statement", "qa", 1): {"amendment": amendment}})
    review_id = convene()
    runner = ReviewRunner(db, provider)
    # Whoever speaks in round 2 objects to every pending amendment.
    original = provider.complete

    def objecting(request):
        if request.round == 2:
            pending = [a.number for a in request.review.amendments if a.status == "pending"]
            provider.overrides[("statement", request.speaker_id, 2)] = {"objects_to_amendments": pending}
        return original(request)

    provider.complete = objecting
    state = runner.run(review_id)
    [record] = state.amendments
    assert (record.status, record.resolution) == ("alternative", "objected")
    assert record.objected_by == ["security", "senior-developer"]
    assert state.proposals[state.items[0].id] == "Reintentar cinco veces con espera"


def test_last_round_amendment_is_not_debated(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({("statement", "qa", 2): {"amendment": amendment}})
    state = ReviewRunner(db, provider).run(convene())
    assert (state.amendments[0].status, state.amendments[0].resolution) == ("alternative", "not_debated")


def test_unanswered_evidenced_objection_beats_the_vote(db, convene, scripted):
    provider = scripted({("statement", "qa", 2): {"stance": "rebut", "evidence": VERIFIED,
                                                  "vote": {"vote": "against", "reason": "no"}}})
    state = ReviewRunner(db, provider).run(convene())
    item_id = state.items[0].id
    assert moderator.tally(state, item_id) == {"for": 2, "against": 1, "abstain": 0}
    assert moderator.item_outcome(state, item_id) == "disagreement"


def test_objection_without_verified_quote_does_not_block(db, convene, scripted):
    provider = scripted({("statement", "qa", 2): {"stance": "rebut", "evidence": INVENTED,
                                                  "vote": {"vote": "against", "reason": "no"}}})
    state = ReviewRunner(db, provider).run(convene())
    assert moderator.item_outcome(state, state.items[0].id) == "agreement"


def test_answered_objection_does_not_block(db, convene, scripted):
    provider = scripted({
        ("statement", "security", 1): {"stance": "rebut", "evidence": VERIFIED},
        ("statement", "qa", 1): {"stance": "qualify", "target": "security"},
        ("statement", "security", 2): {"stance": "rebut", "evidence": VERIFIED},
        ("statement", "senior-developer", 2): {"stance": "rebut", "target": "security"},
    })
    state = ReviewRunner(db, provider).run(convene())
    assert moderator.unanswered_objections(state, state.items[0].id) == []


def test_objection_answered_once_stays_answered_when_repeated(db, convene, scripted):
    # Security objects in round 1 and is answered; repeating it in the last round, where
    # nobody can reply, does not bring it back: who speaks last does not decide.
    provider = scripted({
        ("statement", "security", 1): {"stance": "rebut", "evidence": VERIFIED},
        ("statement", "qa", 1): {"stance": "qualify", "target": "security"},
        ("statement", "security", 2): {"stance": "rebut", "evidence": VERIFIED},
    })
    state = ReviewRunner(db, provider).run(convene())
    assert moderator.unanswered_objections(state, state.items[0].id) == []


def test_last_round_is_blind(db, convene, scripted):
    provider = scripted({
        ("statement", "security", 1): {"reason": "dicho en la ronda uno"},
        ("statement", "security", 2): {"reason": "dicho en la ronda final"},
        ("statement", "qa", 2): {"reason": "dicho en la ronda final"},
    })
    ReviewRunner(db, provider).run(convene())
    final = [r for r in provider.requests if r.task == "statement" and r.round == 2]
    assert len(final) == 3
    # Everyone reads round 1; nobody reads what the others say in the last round.
    assert all("dicho en la ronda uno" in r.prompt for r in final)
    assert not any("dicho en la ronda final" in r.prompt for r in final)
    # The secretary does read it, to write the minutes.
    assert "dicho en la ronda final" in provider.requests[-1].prompt


def test_minutes_say_what_the_debate_added(db, convene, scripted):
    amendment = {"old_text": "cinco veces", "new_text": "tres veces"}
    provider = scripted({
        # The report answers the question, not the proposal: this is not a change of mind.
        ("initial_report", "qa", 0): {"stance": "qualify"},
        ("statement", "qa", 1): {"stance": "rebut", "amendment": amendment},
        ("statement", "qa", 2): {"stance": "support", "changed_position": True,
                                 "convinced_by": "el dato de security sobre los reintentos"},
    })
    ReviewRunner(db, provider).run(convene())
    row = db.execute("SELECT payload, markdown FROM minutes").fetchone()
    added = json.loads(row["payload"])["contribution"]
    assert added["rounds"] == 2 and added["amendments_incorporated"] == [1]
    [change] = added["position_changes"]
    assert (change["profile_id"], change["before"], change["after"]) == ("qa", "rebut", "support")
    assert "## Qué aportó el debate" in row["markdown"]
    assert "de «Rebate» a «Apoya». Le convenció: el dato de Edurne sobre los reintentos" in row["markdown"]


def test_minutes_say_so_when_the_debate_added_nothing(db, convene, scripted):
    ReviewRunner(db, scripted()).run(convene())
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()["markdown"]
    assert "Nada: las rondas no cambiaron ninguna postura ni el texto de la propuesta" in markdown


def test_jsonl_export_has_every_call_in_order(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    lines = list(call_log_lines(db, review_id))
    assert len(lines) == estimate_calls(3, 2)
    assert '"task": "initial_report"' in lines[0] and '"task": "minutes"' in lines[-1]


def test_unknown_ids_in_answers_are_dropped(db, convene, scripted):
    provider = scripted({("statement", "qa", 1): {"target": "nobody", "objects_to_amendments": [999]}})
    state = ReviewRunner(db, provider).run(convene())
    statement = state.statement_of("qa", 1)
    assert statement.stances[0].target is None


def test_unusable_answer_interrupts_but_the_call_still_counts(db, convene, scripted):
    provider = scripted({("initial_report", "qa", 0): {"item": 999}})
    review_id = convene()
    state = ReviewRunner(db, provider).run(review_id)
    assert state.status == "interrupted" and "ModelOutputError" in state.stop_reason
    # The third call was made (and paid for) even though its answer was useless, and so
    # was the one that asked for it again: an answer about no agenda item gets one retry.
    assert load_review(db, review_id).calls_made == 4
    assert len(list(call_log_lines(db, review_id))) == 4


def test_unusable_answers_cannot_get_past_the_call_cap(db, convene, scripted):
    provider = scripted({("initial_report", "senior-developer", 0): {"item": 999}})
    review_id = convene(max_calls=3)
    runner = ReviewRunner(db, provider)
    for _ in range(5):  # Retrying keeps failing, but never beyond the cap.
        state = runner.run(review_id)
    assert (state.calls_made, state.stop_reason) == (3, "call_limit")


def test_unexpected_error_does_not_leave_the_review_running(db, convene, scripted):
    provider = scripted()
    provider.complete = lambda request: (_ for _ in ()).throw(KeyError("bug"))
    review_id = convene()
    with pytest.raises(KeyError):
        ReviewRunner(db, provider).run(review_id)
    state = load_review(db, review_id)
    assert state.status == "interrupted" and state.stop_reason.startswith("internal_error")


def test_initial_reports_take_the_seat_as_turn(db, convene, scripted):
    state = ReviewRunner(db, scripted()).run(convene())
    assert [s.turn for s in state.statements_in(0)] == [1, 2, 3]


def test_next_speaker_already_sees_checked_quotes(db, convene, scripted):
    provider = scripted({("statement", "senior-developer", 1): {"evidence": VERIFIED}})
    ReviewRunner(db, provider).run(convene())
    second = next(r for r in provider.requests if r.round == 1 and r.speaker_id == "security")
    assert "[verified]" in second.prompt


def test_left_out_files_are_named_in_the_prompt(db, convene, scripted, project_folder):
    (project_folder / "big.py").write_text("x = 1\n" * 30_000, newline="\n")
    provider = scripted()
    ReviewRunner(db, provider).run(convene())
    assert all("Not sent, they did not fit: big.py" in r.prompt for r in provider.requests
               if r.task == "initial_report")


def test_models_see_numbers_not_database_ids(db, convene, scripted):
    """In a second review items and amendments have higher ids; prompts still say 1."""
    ReviewRunner(db).run(convene())
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({("statement", "qa", 1): {"amendment": amendment}})
    agenda = [AgendaItemInput(title="Reintentos"), AgendaItemInput(title="Registros")]
    state = ReviewRunner(db, provider).run(convene(agenda=agenda))
    assert [i.position for i in state.items] == [1, 2] and state.items[0].id > 1
    assert state.amendments[0].id > 1 and state.amendments[0].number == 1
    round_two = next(r for r in provider.requests if r.task == "statement" and r.round == 2)
    assert "- Item 1: Reintentos" in round_two.prompt and "- Item 2: Registros" in round_two.prompt
    assert "Amendment 1 on item 1 by" in round_two.prompt
    # Answers about item 1 are stored on the first item, whatever its id.
    assert {st.agenda_item_id for s in state.statements for st in s.stances} == {i.id for i in state.items}


def test_one_objection_does_not_beat_an_amendment_others_back(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({
        ("statement", "qa", 1): {"amendment": amendment},
        ("statement", "security", 2): {"supports_amendments": ["Amendment 1 on item 1"]},
        ("statement", "senior-developer", 2): {"supports_amendments": [1], "objects_to_amendments": [1]},
    })
    state = ReviewRunner(db, provider).run(convene())
    [record] = state.amendments
    assert record.supported_by == ["security"] and record.objected_by == ["senior-developer"]
    # The proposer and one more back it; one objects: it goes in.
    assert record.status == "incorporated"
    assert state.proposals[state.items[0].id] == "Reintentar cinco veces sin espera"
    minutes = db.execute("SELECT payload, markdown FROM minutes").fetchone()
    # The minutes still say who did not want it.
    assert "Se opusieron: Miren." in minutes["markdown"]


def test_one_objection_beats_an_amendment_nobody_else_backs(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({
        ("statement", "qa", 1): {"amendment": amendment},
        ("statement", "security", 2): {"objects_to_amendments": [1]},
    })
    state = ReviewRunner(db, provider).run(convene())
    [record] = state.amendments
    assert (record.status, record.resolution) == ("alternative", "objected")
    assert state.proposals[state.items[0].id] == "Reintentar cinco veces con espera"
    minutes = db.execute("SELECT payload, markdown FROM minutes").fetchone()
    assert "Se opusieron tantos como la apoyaban, o más" in minutes["markdown"]
    # QA voted for the final text but wanted its amendment: the minutes say so.
    assert "Prefería la enmienda 1, que quedó fuera." in minutes["markdown"]


def test_no_one_supports_or_objects_to_their_own_amendment(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({
        ("statement", "qa", 1): {"amendment": amendment},
        ("statement", "qa", 2): {"objects_to_amendments": [1], "supports_amendments": [1]},
    })
    [record] = ReviewRunner(db, provider).run(convene()).amendments
    assert record.objected_by == [] and record.supported_by == []
    assert record.status == "incorporated"


def test_the_minutes_say_what_the_review_spent(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    payload = db.execute("SELECT payload FROM minutes WHERE review_id = ?", (review_id,)).fetchone()[0]
    spending = json.loads(payload)["spending"]
    assert spending["calls"] == estimate_calls(3, 2) and spending["input_tokens"] > 0
    assert spending["models"] == []  # The demo is not a model.


def test_each_speaker_counts_once_with_the_last_thing_they_said(db, convene, scripted):
    # As in a real review: speaking order in round 1 is senior, security, qa.
    amendment = {"old_text": "con espera", "new_text": "sin espera"}
    provider = scripted({
        ("statement", "senior-developer", 1): {"amendment": amendment},
        ("statement", "security", 1): {"objects_to_amendments": [1]},
        ("statement", "security", 2): {"objects_to_amendments": [1]},
        ("statement", "qa", 1): {"supports_amendments": [1]},
        ("statement", "qa", 2): {"objects_to_amendments": [1]},
    })
    state = ReviewRunner(db, provider).run(convene())
    assert moderator.turn_order(state, 1) == ["senior-developer", "security", "qa"]
    [record] = state.amendments
    assert record.status == "alternative"
    # Security objected twice but is named once; QA changed their mind.
    assert record.objected_by == ["security", "qa"] and record.supported_by == []
    # Only the proposer still backs it at the end.
    payload = json.loads(db.execute("SELECT payload FROM minutes").fetchone()[0])
    preferred = {v["voter_id"]: v["preferred"] for v in payload["items"][0]["votes"]}
    assert preferred == {"senior-developer": [1], "security": [], "qa": []}


def test_validating_says_whether_the_decision_holds_as_it_was_taken(db, convene, scripted):
    decision = "Reintentar cinco veces con espera"
    provider = scripted({
        ("statement", "qa", 1): {
            "amendment": {"old_text": "con espera", "new_text": "con espera exponencial"},
        },
        ("minutes", None, None): {"items": [
            {"item": 1, "agreement": "Se acepta con espera exponencial.",
             "fails_if_unchanged": ["Con espera fija, los reintentos saturan el servidor."]},
        ]},
    })
    review_id = convene(
        review_type="validate_decision",
        agenda=[reviews.AgendaItemInput(title="Reintentos", description=decision)],
    )
    ReviewRunner(db, provider).run(review_id)
    minutes_prompt = next(r.prompt for r in provider.requests if r.task == "minutes")
    assert "does not hold as it was taken" in minutes_prompt
    item = json.loads(db.execute("SELECT payload FROM minutes").fetchone()[0])["items"][0]
    assert item["verdict"] == "holds_amended" and item["original_proposal"] == decision
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()[0]
    assert "No se sostiene tal como se tomó; solo con cambios (Acuerdo sobre el texto enmendado)" in markdown
    assert "Con espera fija, los reintentos saturan el servidor." in markdown
    assert "no votaron esta frase, sino el texto final" in markdown
    # The amendment that went in is named, not only counted.
    assert "Enmienda 1 (Amaia): «con espera» pasa a «con espera exponencial»." in markdown


def test_the_vote_shows_its_text_and_the_minutes_answer_the_person(db, convene, scripted):
    decision = "Reintentar cinco veces."
    provider = scripted({
        ("statement", "qa", 1): {"amendment": {"old_text": "", "new_text": "Se avisa al terminar."}},
        ("minutes", None, None): {"items": [
            {"item": 1, "agreement": "Se acepta.", "answer": "Sí, avisando al terminar."},
        ]},
    })
    review_id = convene(
        review_type="validate_decision",
        agenda=[reviews.AgendaItemInput(title="Reintentos", description=decision)],
    )
    ReviewRunner(db, provider).run(review_id)
    payload, markdown = db.execute("SELECT payload, markdown FROM minutes").fetchone()
    [item] = json.loads(payload)["items"]
    # The decision stays whole and a sentence was added: conditions, not a change.
    assert item["verdict"] == "holds_with_conditions"
    assert "Se sostiene, con las condiciones" in markdown
    result, ballot = markdown.split("## Votación")
    assert "Respuesta a lo que planteaste: Sí, avisando al terminar." in result
    assert "Se vota este texto:" in ballot and f"> {item['final_proposal']}" in ballot
    assert "Se avisa al terminar." in item["final_proposal"]


@pytest.mark.parametrize(("final", "verdict"), [
    ("El precio será 4 €", "holds"),
    ("El precio será 4 €. Se revisa en junio.", "holds_with_conditions"),
    ("El precio será 4 €, pero solo en junio.", "holds_amended"),
    ("El precio será 4 € o menos.", "holds_amended"),
    ("El precio será 5 €. Se revisa en junio.", "holds_amended"),
])
def test_added_sentences_are_conditions_and_other_edits_are_changes(final, verdict):
    state = SimpleNamespace(original_proposals={1: "El precio será 4 €."}, proposals={1: final})
    assert moderator.decision_verdict(state, 1, "agreement") == verdict


def test_evidence_from_a_web_page_is_kept_unchecked(db, convene, scripted):
    web = {"basis": "web", "path": "https://example.org/precios", "quote": "0,05 € por SMS"}
    script = scripted({("initial_report", "qa", 0): {"evidence": [web]}})
    state = ReviewRunner(db, script).run(convene(rounds=1))
    assert state.status == "minutes_draft"
    [evidence] = [e for s in state.statements for st in s.stances for e in st.evidence if e.basis == "web"]
    assert evidence.check_status == "unchecked" and evidence.path == "https://example.org/precios"


def test_a_rebuttal_that_defends_the_proposal_is_not_an_objection():
    from asamblea.engine import moderator
    from asamblea.engine.state import EvidenceRecord, StanceRecord, StatementRecord

    def statement(profile, turn, target):
        evidence = [EvidenceRecord(id=turn, basis="code", quote="x", check_status="verified")]
        stance = StanceRecord(id=turn, agenda_item_id=1, stance="rebut", reason="r", target=target,
                              evidence=evidence)
        return StatementRecord(id=turn, profile_id=profile, round=1, turn=turn, stances=[stance])

    class State:
        statements = [statement("b", 1, None), statement("a", 2, "b")]
        votes = []
        review_type = "code_review"
        deep_reading = False

    # A answered B's objection; A's own rebuttal was aimed at B, not at the proposal.
    assert moderator.unanswered_objections(State, 1) == []


def test_the_minutes_say_what_each_speaker_brought(db, convene, scripted):
    amendment = {"old_text": "con espera", "new_text": "con espera exponencial"}
    provider = scripted({
        ("statement", "qa", 1): {"amendment": amendment, "stance": "qualify", "evidence": VERIFIED},
    })
    review_id = convene()
    state = ReviewRunner(db, provider).run(review_id)
    brought = {e["profile_id"]: e for e in moderator.speaker_contributions(state)["speakers"]}
    assert brought["qa"]["amendments"] == [1] and brought["qa"]["amendments_incorporated"] == [1]
    assert brought["qa"]["own_places"] == 1 and not brought["qa"]["nothing_own"]
    # Security only agreed, and cited nothing of its own.
    assert brought["security"]["nothing_own"]
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()[0]
    assert "## Qué aportó cada ponente" in markdown
    assert "enmiendas que presentó: 1 (entraron 1)" in markdown
    assert "**Edurne (Analista de seguridad)**: nada propio" in markdown


def test_two_speakers_who_look_at_the_same_and_judge_alike_are_pointed_out(db, convene, scripted):
    quotes = {3: "MAX_RETRIES = 5", 6: "def send(message):", 8: "time.sleep(2 ** attempt)", 9: "return False"}
    same = {"evidence": [{"basis": "code", "path": "app.py", "line": n, "quote": q}
                         for n, q in quotes.items()]}
    provider = scripted({
        ("statement", "qa", 1): same,
        ("statement", "security", 1): same,
        ("statement", "senior-developer", 1): {"evidence": VERIFIED},
    })
    state = ReviewRunner(db, provider).run(convene())
    [overlap] = moderator.speaker_contributions(state)["overlaps"]
    assert overlap["speakers"] == ["security", "qa"] and overlap["percent"] == 100
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()[0]
    assert "## Conviene que lo mires tú" in markdown
    assert (
        "Edurne (Analista de seguridad) y Amaia (Ingeniera de QA) miraron y juzgaron casi lo mismo: "
        "coinciden en 4 de 4"
    ) in markdown
    assert markdown.count("coinciden en 4 de 4") == 1


def test_the_minutes_only_point_at_what_does_not_add_up():
    quiet = {"speakers": {}, "findings": [], "effort": {"over_by": 0}, "uncited_files": []}
    assert minutes_markdown.attention_lines(quiet) == []
    assert "Conviene que lo mires" not in "\n".join(minutes_markdown._attention(quiet))
    finding = {"number": 3, "seen_by_one": False, "rebutted_by": [], "citations": {"not_found": 1}}
    loud = {**quiet, "findings": [finding], "effort": {"over_by": 1.5, "available": 15},
            "uncited_files": ["a.py", "b.py"]}
    lines = minutes_markdown.attention_lines(loud)
    assert len(lines) == 3
    assert "Se pasa 1,5 h de las 15 h" in lines[0] and "3" in lines[1] and "2" in lines[2]


def test_an_unreadable_answer_is_asked_for_once_more(db, convene, scripted):
    class Garbled(scripted):
        """The first statement of QA comes back cut; the second time it is whole."""
        garbled = 0

        def complete(self, request):
            result = super().complete(request)
            key = (request.task, request.speaker_id, request.round)
            if key == ("statement", "qa", 1) and not self.garbled:
                self.garbled += 1
                return result.model_copy(update={"text": result.text[:20]})
            return result

    provider = Garbled({})
    review_id = convene()
    state = ReviewRunner(db, provider).run(review_id)
    assert state.status == "minutes_draft" and state.statement_of("qa", 1)
    asked = [r for r in provider.requests if (r.task, r.speaker_id, r.round) == ("statement", "qa", 1)]
    assert len(asked) == 2 and "could not be read" in asked[1].prompt
    # The second call was made and counts.
    calls = db.execute("SELECT calls_made FROM review WHERE id = ?", (review_id,)).fetchone()[0]
    assert calls == len(provider.requests)


def test_an_answer_unreadable_twice_stops_the_assembly(db, convene, scripted):
    class Broken(scripted):
        def complete(self, request):
            result = super().complete(request)
            if (request.task, request.speaker_id) == ("statement", "qa"):
                return result.model_copy(update={"text": "no json here"})
            return result

    provider = Broken({})
    state = ReviewRunner(db, provider).run(convene())
    assert state.status == "interrupted" and "ModelOutputError" in state.stop_reason
    assert len([r for r in provider.requests if r.speaker_id == "qa" and r.task == "statement"]) == 2


def test_a_speaker_who_gives_no_vote_is_asked_again_and_never_counted_as_abstaining(
    db, convene, scripted
):
    class NoVote(scripted):
        """QA never votes; security forgets the first time."""
        forgot = 0

        def complete(self, request):
            result = super().complete(request)
            if request.task != "statement" or request.round != request.review.final_round:
                return result
            forgets = request.speaker_id == "security" and not self.forgot
            if request.speaker_id == "qa" or forgets:
                self.forgot += request.speaker_id == "security"
                body = json.loads(result.text)
                for item in body["items"]:
                    item.pop("vote", None)
                return result.model_copy(update={"text": json.dumps(body)})
            return result

    provider = NoVote({})
    review_id = convene()
    state = ReviewRunner(db, provider).run(review_id)
    assert state.status == "minutes_draft"
    votes = {v.voter_id: v.vote for v in state.votes if v.voter_kind == "speaker"}
    # Security voted the second time it was asked; QA was asked twice and has no vote.
    assert votes == {"senior-developer": "for", "security": "for"}
    final = [r.speaker_id for r in provider.requests if r.task == "statement" and r.round == 2]
    assert final.count("qa") == 2 and final.count("security") == 2
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()[0]
    assert "No votó: Amaia (Ingeniera de QA)." in markdown
    assert "Abstención" not in markdown.split("## Votación")[1].split("##")[0]


def test_a_finding_is_checked_only_by_a_citation_that_exists(db, convene, scripted):
    raised = {"new_findings": [{"item": 1, "text": "No hay espera", "evidence": VERIFIED}]}
    def confirm(evidence):
        return {"findings": [{"number": 1, "stance": "support", "reason": "", "evidence": evidence}]}
    provider = scripted({
        ("statement", "senior-developer", 1): {"_top": raised},
        ("statement", "security", 2): {"_top": confirm(INVENTED)},
        ("statement", "qa", 2): {"_top": confirm([{"basis": "general_knowledge"}])},
    })
    state = ReviewRunner(db, provider).run(convene(rounds=3))
    [finding] = [f for f in moderator.findings_summary(state) if f["text"] == "No hay espera"]
    # An invented quote and "general knowledge" confirm nothing: one speaker saw it.
    assert finding["confirmed_by"] == [] and finding["seen_by_one"]


def test_a_real_connection_gets_the_calls_it_still_needs_not_an_open_cap(db, project, convene, scripted):
    from asamblea.engine.connections import create_claude_code_connection

    real = create_claude_code_connection(db, project.workspace_id, "Claude")
    review_id = convene(connection_id=real.id, max_calls=4)
    state = ReviewRunner(db, scripted({})).run(review_id)
    assert (state.stop_reason, state.calls_made) == ("call_limit", 4)
    # What the screen sends to go on: no figure. The cap rises to what is left, plus the margin.
    reviews.raise_call_limit(db, review_id, None)
    cap = db.execute("SELECT max_calls FROM review WHERE id = ?", (review_id,)).fetchone()[0]
    assert cap == estimate_calls(3, 2) + reviews.CALL_CAP_MARGIN
    assert ReviewRunner(db, scripted({})).run(review_id).status == "minutes_draft"


def test_a_rebuttal_in_a_report_is_not_an_objection_to_a_proposal_that_did_not_exist(
    db, convene, scripted
):
    report = {"stance": "rebut", "reason": "El código falla", "evidence": VERIFIED}
    provider = scripted({("initial_report", "qa", 0): report})
    state = ReviewRunner(db, provider).run(convene())
    # QA rebutted the code in her report and then said nothing against the proposal.
    assert moderator.unanswered_objections(state, state.items[0].id) == []
    # Validating without a reading, the report is about the decision itself: it counts.
    review_id = convene(review_type="validate_decision",
                        agenda=[AgendaItemInput(title="Reintentos", description="Reintentar cinco veces")])
    silent = {"stance": "rebut", "reason": "Sigue fallando", "evidence": VERIFIED,
              "vote": {"vote": "against", "reason": "no"}}
    provider = scripted({("initial_report", "qa", 0): report, ("statement", "qa", 1): silent,
                         ("statement", "qa", 2): silent})
    state = ReviewRunner(db, provider).run(review_id)
    assert [o.profile_id for o in moderator.unanswered_objections(state, state.items[0].id)] == ["qa"]


def test_the_secretary_gets_no_files_and_voters_are_told_the_real_amendment_rule(db, convene, scripted):
    provider = scripted({})
    ReviewRunner(db, provider).run(convene())
    by_task = {r.task: r for r in provider.requests}
    assert not by_task["proposal"].read_files and not by_task["minutes"].read_files
    last = [r for r in provider.requests if r.task == "statement" and r.round == 2][0]
    assert "more support than objection" in last.prompt
    assert "nobody objects to" not in last.prompt


def test_a_null_in_a_secondary_field_does_not_spoil_the_answer():
    from asamblea.engine.schemas import MinutesDraft, ModelOutputError, StatementAnswer, parse_answer

    said = parse_answer(
        '{"items": [{"item": 1, "stance": "support", "reason": "ok", "evidence": null, '
        '"amendment": null, "target": null}], "findings": null}', StatementAnswer,
    )
    assert said.items[0].evidence == [] and said.findings == []
    draft = parse_answer('{"summary": "Resumen", "items": [], "tasks": null}', MinutesDraft)
    assert draft.summary == "Resumen"
    # A required field that is null is still missing.
    with pytest.raises(ModelOutputError):
        parse_answer('{"items": [{"item": 1, "stance": null, "reason": "ok"}]}', StatementAnswer)


def test_the_time_of_the_first_call_counts(db, convene, scripted):
    from asamblea.engine.spending import review_spending

    review_id = convene(deep_reading=True)
    ReviewRunner(db, scripted()).run(review_id)
    row = db.execute("SELECT started_at, created_at FROM call_log").fetchone()
    assert row["started_at"] and row["started_at"] <= row["created_at"]
    # The only call took three minutes: the minutes of the review are not zero.
    db.execute("UPDATE call_log SET started_at = '2026-12-23T10:00:00+00:00',"
               " created_at = '2026-12-23T10:03:00+00:00'")
    assert review_spending(db, review_id).minutes == 3


def test_exploring_options_ends_in_preferences_not_in_a_vote(db, convene, scripted):
    chosen = {"prefers": "Empezar por un monolito", "reason": "Cuesta menos de cambiar."}
    provider = scripted({
        ("statement", "qa", 1): {"vote": chosen},
        ("statement", "security", 1): {
            "vote": {"prefers": "No hacerlo todavía", "reason": "Falta saber quién lo usa."}
        },
    })
    review_id = convene(review_type="explore_options", rounds=1)
    state = ReviewRunner(db, provider).run(review_id)
    last = next(r for r in provider.requests if r.task == "statement")
    # The premise is open to question, and the last round asks for a choice, not a vote.
    assert "Nobody votes for or against here" in last.prompt
    assert "an option may be to do something else, or not to do it at all" in last.prompt
    assert '"prefers"' in last.prompt and "for | against | abstain" not in last.prompt
    prefers = {v.voter_id: v.prefers for v in state.votes}
    assert prefers["qa"] == "Empezar por un monolito" and prefers["security"] == "No hacerlo todavía"
    assert moderator.item_outcome(state, state.items[0].id) == "preferences"
    markdown = db.execute("SELECT markdown FROM minutes").fetchone()[0]
    assert "## Qué elegiría cada uno" in markdown and "## Votación" not in markdown
    assert "Elegiría: Empezar por un monolito. Cuesta menos de cambiar." in markdown
    assert "Sin votación: cada ponente dice qué opción elegiría" in markdown


def test_citations_left_unchecked_by_a_cut_are_checked_on_resume(db, convene, monkeypatch):
    from asamblea.engine.store import ReviewStore

    review_id = convene()
    check, calls = ReviewStore.check_citations, []

    def cut_once(self, state):
        calls.append(1)
        if len(calls) == 3:  # after a statement was saved, before its citations are checked
            raise RuntimeError("power cut")
        return check(self, state)

    monkeypatch.setattr(ReviewStore, "check_citations", cut_once)
    with pytest.raises(RuntimeError):
        ReviewRunner(db).run(review_id)
    pending = "SELECT COUNT(*) FROM evidence e JOIN stance s ON s.id = e.stance_id JOIN statement t" \
              " ON t.id = s.statement_id WHERE t.review_id = ? AND e.check_status IS NULL"
    assert db.execute(pending, (review_id,)).fetchone()[0] > 0

    state = ReviewRunner(db).run(review_id)
    assert state.status == "minutes_draft"
    assert db.execute(pending, (review_id,)).fetchone()[0] == 0


def test_the_person_stops_the_review_before_the_next_call_and_resumes(db, convene, scripted):
    review_id = convene()
    asked = []

    def after_two(review):
        asked.append(review)
        return len(asked) > 2

    state = ReviewRunner(db, scripted(), should_stop=after_two).run(review_id)
    # The two calls made are kept; the third was never made.
    assert (state.status, state.stop_reason, state.calls_made) == ("interrupted", "stopped_by_person", 2)

    state = ReviewRunner(db, scripted()).run(review_id)
    assert state.status == "minutes_draft" and state.calls_made == estimate_calls(3, 2)
