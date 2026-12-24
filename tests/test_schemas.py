import json

import pytest

from asamblea.engine.schemas import (
    InitialReport,
    ModelOutputError,
    ProposalDraft,
    StatementAnswer,
    parse_answer,
)

GOOD = '{"items": [{"item": 1, "text": "Hacerlo"}]}'


def test_plain_json():
    assert parse_answer(GOOD, ProposalDraft).items[0].text == "Hacerlo"


def test_code_fence_and_surrounding_text():
    assert parse_answer(f"```json\n{GOOD}\n```", ProposalDraft).items[0].item == 1
    assert parse_answer(f"Aquí va:\n{GOOD}\nFin.", ProposalDraft).items[0].item == 1


def test_extra_fields_are_ignored():
    text = '{"items": [{"item": 1, "text": "x", "mood": "happy"}], "note": 1}'
    assert parse_answer(text, ProposalDraft).items[0].text == "x"


@pytest.mark.parametrize("bad", ["no json here", "{broken", '{"items": []}', '{"items": [{"text": "x"}]}'])
def test_bad_answers(bad):
    with pytest.raises(ModelOutputError):
        parse_answer(bad, InitialReport)


def test_text_after_the_json_is_ignored():
    text = GOOD + "\nEspero que sirva {de algo}."
    assert parse_answer(text, ProposalDraft).items[0].text == "Hacerlo"


def test_objections_keep_the_amendment_number_when_the_model_copies_the_whole_line():
    item = {"item": 3, "stance": "rebut", "reason": "No"}
    objections = ["Amendment 11 on item 3 by devils-advocate", "12", 13, "ninguna", True]
    text = json.dumps({"items": [{**item, "objects_to_amendments": objections}]})
    assert parse_answer(text, StatementAnswer).items[0].objects_to_amendments == [11, 12, 13]


def test_one_badly_formed_citation_does_not_throw_the_answer_away():
    from asamblea.engine.schemas import Evidence

    assert Evidence.model_validate({"basis": "code", "line": "12-14"}).line == 12
    assert Evidence.model_validate({"basis": "code", "line": "cerca del final"}).line is None
    assert Evidence.model_validate({"basis": "url"}).basis == "web"
    assert Evidence.model_validate({"basis": "intuición"}).basis == "assumption"


@pytest.mark.parametrize("amendment", ["Add: earlier delays do not count.", {"reason": "no text"}, 7])
def test_an_amendment_that_cannot_be_applied_is_left_out_not_the_answer(amendment):
    raw = json.dumps(
        {"items": [{"item": 1, "stance": "qualify", "reason": "It does not say.", "amendment": amendment}]}
    )
    item = parse_answer(raw, StatementAnswer).items[0]
    assert item.amendment is None and item.reason == "It does not say."
    # It is noted, so the room can say that an amendment was lost.
    assert item.amendment_left_out


def test_a_well_formed_amendment_is_kept():
    raw = json.dumps(
        {"items": [{"item": 1, "stance": "qualify", "reason": "r", "amendment": {"new_text": "One more."}}]}
    )
    item = parse_answer(raw, StatementAnswer).items[0]
    assert item.amendment.new_text == "One more." and not item.amendment_left_out


def test_a_citation_that_cannot_be_read_is_dropped_and_the_answer_kept():
    import json

    from asamblea.engine.schemas import InitialReport, parse_answer

    answer = parse_answer(
        json.dumps({"items": [{
            "item": 1, "stance": "rebut", "reason": "Falla con la eñe.",
            "evidence": [
                "app.py:12",  # a bare string, not a citation
                {"basis": "code", "path": ["app.py"], "quote": "x"},  # a list where the path goes
                {"basis": "code", "path": "app.py", "line": 12, "quote": "MAX_RETRIES = 5"},
            ],
        }]}),
        InitialReport,
    )
    [item] = answer.items
    assert item.reason == "Falla con la eñe."
    assert [(e.path, e.line) for e in item.evidence] == [("app.py", 12)]
