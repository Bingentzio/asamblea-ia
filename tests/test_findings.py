"""Findings: the list the rounds are about, and closing early when nothing is left to debate."""

import json

from asamblea.engine import moderator, reviews
from asamblea.engine.reviews import estimate_calls
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.schemas import StatementAnswer, parse_answer

VERIFIED = [{"basis": "code", "path": "app.py", "line": 3, "quote": "MAX_RETRIES = 5"}]
LISTED = {
    "_top": {
        "findings": [
            {"item": 1, "text": "Cinco reintentos saturan el servidor", "raised_by": ["qa", "nobody"]},
            {"item": 1, "text": "Falta una espera entre reintentos", "raised_by": ["qa", "security"]},
            {"item": 9, "text": "De un punto que no existe", "raised_by": ["qa"]},
        ]
    }
}


def test_the_secretary_lists_the_findings_and_the_rounds_are_about_them(db, convene, scripted):
    provider = scripted({
        ("initial_report", "qa", 0): {"reason": "motivo largo del informe previo"},
        ("proposal", None, None): LISTED,
    })
    state = ReviewRunner(db, provider).run(convene())
    assert [(f.number, f.raised_by) for f in state.findings] == [(1, ["qa"]), (2, ["qa", "security"])]
    in_round = next(r for r in provider.requests if r.task == "statement")
    assert "Finding 1 (item 1, from the initial reports), raised by" in in_round.prompt
    assert "[only one speaker saw it; nobody has checked it]" in in_round.prompt
    # A speaker reads the list and where each one stood, not every report whole.
    assert "motivo largo del informe previo" not in in_round.prompt
    assert "Stances in the initial reports:" in in_round.prompt
    # The secretary reads everything to write the minutes.
    assert "motivo largo del informe previo" in provider.requests[-1].prompt


def test_without_findings_the_rounds_read_the_whole_debate(db, convene, scripted):
    provider = scripted({("initial_report", "qa", 0): {"reason": "motivo largo del informe previo"}})
    ReviewRunner(db, provider).run(convene())
    in_round = next(r for r in provider.requests if r.task == "statement")
    assert "motivo largo del informe previo" in in_round.prompt


def test_speakers_confirm_rebut_and_raise_findings(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {
            "findings": [
                {"number": "Finding 1", "stance": "support", "reason": "lo he visto", "evidence": VERIFIED},
                {"number": 7, "stance": "rebut", "reason": "no existe"},
            ],
            "new_findings": [{"item": 1, "text": "No se registra el fallo", "evidence": VERIFIED}],
        }},
        ("statement", "senior-developer", 1): {"_top": {
            "findings": [{"number": 2, "stance": "rebut", "reason": "sí hay espera"}],
        }},
        ("statement", "senior-developer", 2): {"_top": {
            # The last round is blind: a finding raised in it could not be answered.
            "new_findings": [{"item": 1, "text": "Demasiado tarde"}],
        }},
    })
    state = ReviewRunner(db, provider).run(convene())
    summary = {f["number"]: f for f in moderator.findings_summary(state)}
    assert summary[1]["confirmed_by"] == ["security"] and not summary[1]["seen_by_one"]
    assert summary[2]["rebutted_by"] == ["senior-developer"]
    assert (summary[3]["text"], summary[3]["round"], summary[3]["raised_by"]) == (
        "No se registra el fallo", 1, ["security"])
    assert summary[3]["seen_by_one"] and len(summary) == 3
    # Evidence given for a finding is checked like any other.
    said = state.statement_of("security", 1).findings
    assert [e.check_status for s in said for e in s.evidence] == ["verified", "verified"]
    # A stance on a finding is not a stance on the proposal.
    assert len(state.statement_of("security", 1).stances) == 1

    row = db.execute("SELECT payload, markdown FROM minutes").fetchone()
    added = json.loads(row["payload"])["contribution"]
    assert added["findings_in_rounds"] == [3]
    assert added["findings_confirmed"] == 1 and added["findings_rebutted"] == 1
    assert added["confirmed_numbers"] == [1] and added["rebutted_numbers"] == [2]
    assert "Hallazgos que otro ponente comprobó: 1." in row["markdown"]
    # One table, the rebutted first and the one nobody checked before the confirmed.
    table = [line for line in row["markdown"].splitlines() if line.startswith("| ")]
    assert table[0] == "| N.º | Hallazgo | Lo señaló | Qué fue de él |"
    assert [line.split(" | ")[0] for line in table[1:]] == ["| 2", "| 3", "| 1"]
    assert "| 3 | No se registra el fallo | " in row["markdown"]
    assert table[2].endswith("| Nadie lo contrastó |")
    assert "## Lo que solo vio uno" not in row["markdown"]
    assert "Hallazgos que nacieron en las rondas, no en los informes: 3." in row["markdown"]


def test_one_bad_finding_does_not_throw_the_answer_away():
    text = json.dumps({
        "items": [{"item": 1, "stance": "support", "reason": "ok"}],
        "findings": [{"number": 1, "stance": "maybe"}, {"number": 2, "stance": "rebut"}, "nonsense"],
        "new_findings": "none",
    })
    answer = parse_answer(text, StatementAnswer)
    assert [f.number for f in answer.findings] == [2] and answer.new_findings == []


def test_unanimous_reports_go_straight_to_the_vote(db, convene, scripted):
    provider = scripted()
    state = ReviewRunner(db, provider).run(convene(close_early=True))
    assert state.status == "minutes_draft"
    assert (state.rounds_planned, state.closed_early) == (1, "unanimous_reports")
    # 3 reports + the secretary + one round, in which they vote + the minutes.
    assert state.calls_made == 8 < estimate_calls(3, 2)
    assert len([v for v in state.votes if v.voter_kind == "speaker"]) == 3
    assert "todos tenían la misma postura" in db.execute("SELECT markdown FROM minutes").fetchone()[0]


def test_reports_that_differ_are_debated(db, convene, scripted):
    provider = scripted({("initial_report", "qa", 0): {"stance": "rebut"}})
    state = ReviewRunner(db, provider).run(convene(close_early=True))
    assert (state.rounds_planned, state.closed_early) == (2, None)
    assert state.calls_made == estimate_calls(3, 2)


def test_a_round_that_brings_nothing_new_is_the_last_but_one(db, convene, scripted):
    provider = scripted({("initial_report", "qa", 0): {"stance": "rebut"}})
    state = ReviewRunner(db, provider).run(convene(close_early=True, rounds=4))
    # Round 1 was held because the reports differed; it moved nothing, so round 2 is the vote.
    assert (state.rounds_planned, state.closed_early) == (2, "nothing_new")
    assert {s.round for s in state.statements} == {0, 1, 2}


def test_a_round_with_a_new_finding_keeps_the_debate_open(db, convene, scripted):
    provider = scripted({
        ("initial_report", "qa", 0): {"stance": "rebut"},
        ("proposal", None, None): LISTED,
        ("statement", "qa", 1): {"_top": {"new_findings": [{"item": 1, "text": "Algo nuevo"}]}},
    })
    state = ReviewRunner(db, provider).run(convene(close_early=True, rounds=3))
    # Round 1 brought a finding, so round 2 is held; round 2 brought nothing, so 3 is the vote.
    assert state.rounds_planned == 3 and state.closed_early is None


def test_closing_early_is_decided_once_and_survives_a_resume(db, convene, scripted):
    review_id = convene(close_early=True)
    stopped = ReviewRunner(db, scripted(fail_at_call=6)).run(review_id)  # the second speaker of round 1
    assert stopped.status == "interrupted" and stopped.rounds_planned == 1
    state = ReviewRunner(db, scripted()).run(review_id)
    assert state.status == "minutes_draft" and state.rounds_planned == 1
    assert len([v for v in state.votes if v.voter_kind == "speaker"]) == 3


def test_a_qualified_finding_was_not_seen_by_one_alone(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {
            "new_findings": [{"item": 1, "text": "No se registra el fallo"}],
        }},
        ("statement", "qa", 1): {"_top": {
            "findings": [{"number": 3, "stance": "qualify", "reason": "solo en el último intento"}],
        }},
    })
    state = ReviewRunner(db, provider).run(convene(rounds=3))
    summary = {f["number"]: f for f in moderator.findings_summary(state)}
    # Someone else answered it: it no longer rests on one reading.
    assert summary[3]["qualified_by"] == ["qa"] and not summary[3]["seen_by_one"]


def test_refining_your_own_finding_is_not_an_answer(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {
            "new_findings": [{"item": 1, "text": "No se registra el fallo"}],
        }},
        ("statement", "security", 2): {"_top": {
            "findings": [{"number": 3, "stance": "qualify", "reason": "lo afino"}],
        }},
    })
    state = ReviewRunner(db, provider).run(convene(rounds=3))
    summary = {f["number"]: f for f in moderator.findings_summary(state)}
    assert summary[3]["qualified_by"] == [] and summary[3]["seen_by_one"]


def test_going_from_the_report_to_the_proposal_is_not_a_change_of_position(db, convene, scripted):
    provider = scripted({
        ("initial_report", "qa", 0): {"stance": "rebut"},
        ("statement", "qa", 1): {"stance": "qualify", "changed_position": True},
        ("statement", "qa", 2): {"stance": "qualify"},
    })
    state = ReviewRunner(db, provider).run(convene(close_early=True, rounds=4))
    assert moderator.position_changes(state) == []
    # Nor does it keep the debate open.
    assert (state.rounds_planned, state.closed_early) == (2, "nothing_new")


def test_validating_a_decision_the_report_is_already_about_the_proposal(db, convene, scripted):
    provider = scripted({
        ("initial_report", "qa", 0): {"stance": "rebut"},
        ("statement", "qa", 1): {"stance": "support"},
    })
    state = ReviewRunner(db, provider).run(convene(
        review_type="validate_decision",
        agenda=[reviews.AgendaItemInput(title="Reintentos", description="Reintentar cinco veces")],
    ))
    [change] = moderator.position_changes(state)
    assert (change["profile_id"], change["before"], change["after"]) == ("qa", "rebut", "support")


def test_the_last_round_is_only_for_the_vote(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {
            "findings": [{"number": 1, "stance": "qualify", "reason": "solo a veces"}],
        }},
        ("statement", "qa", 2): {"_top": {
            "findings": [{"number": 2, "stance": "rebut", "reason": "dicho sin que nadie pueda contestar"}],
        }},
    })
    state = ReviewRunner(db, provider).run(convene())
    final = next(r for r in provider.requests if r.task == "statement" and r.round == 2)
    # The findings are listed with who answered them, without their words, and not asked about.
    assert "qualified by" in final.prompt and "solo a veces" not in final.prompt
    assert '"findings"' not in final.prompt
    assert state.statement_of("qa", 2).findings == []
    summary = {f["number"]: f for f in moderator.findings_summary(state)}
    assert summary[2]["rebutted_by"] == []


def test_with_a_single_round_findings_are_still_checked(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {
            "findings": [{"number": 1, "stance": "support", "evidence": VERIFIED}],
        }},
    })
    state = ReviewRunner(db, provider).run(convene(rounds=1))
    only = next(r for r in provider.requests if r.task == "statement")
    assert '"findings"' in only.prompt
    assert moderator.findings_summary(state)[0]["confirmed_by"] == ["security"]


def test_a_confirmation_without_evidence_is_not_recorded(db, convene, scripted):
    provider = scripted({
        ("proposal", None, None): LISTED,
        ("statement", "security", 1): {"_top": {"findings": [
            {"number": 1, "stance": "support", "reason": "estoy de acuerdo"},
            {"number": 2, "stance": "support", "evidence": [{"basis": "assumption"}]},
        ]}},
    })
    state = ReviewRunner(db, provider).run(convene())
    assert state.statement_of("security", 1).findings == []
