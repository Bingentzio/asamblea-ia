import json

import pytest

from asamblea.engine.schemas import ModelOutputError, ProposalDraft, StatementAnswer, parse_answer

GOOD = '{"items": [{"agenda_item_id": 1, "text": "Hacerlo"}]}'


def test_plain_json():
    assert parse_answer(GOOD, ProposalDraft).items[0].text == "Hacerlo"


def test_code_fence_and_surrounding_text():
    assert parse_answer(f"```json\n{GOOD}\n```", ProposalDraft).items[0].agenda_item_id == 1
    assert parse_answer(f"Aquí va:\n{GOOD}\nFin.", ProposalDraft).items[0].agenda_item_id == 1


def test_extra_fields_are_ignored():
    text = '{"items": [{"agenda_item_id": 1, "text": "x", "mood": "happy"}], "note": 1}'
    assert parse_answer(text, ProposalDraft).items[0].text == "x"


@pytest.mark.parametrize("bad", ["no json here", "{broken", '{"items": []}', '{"items": [{"text": "x"}]}'])
def test_bad_answers(bad):
    with pytest.raises(ModelOutputError):
        parse_answer(bad, ProposalDraft)


def test_text_after_the_json_is_ignored():
    text = GOOD + "\nEspero que sirva {de algo}."
    assert parse_answer(text, ProposalDraft).items[0].text == "Hacerlo"


def test_objections_keep_the_amendment_number_when_the_model_copies_the_whole_line():
    item = {"agenda_item_id": 3, "stance": "rebut", "reason": "No"}
    objections = ["Amendment 11 on item 3 by devils-advocate", "12", 13, "ninguna", True]
    text = json.dumps({"items": [{**item, "objects_to_amendments": objections}]})
    assert parse_answer(text, StatementAnswer).items[0].objects_to_amendments == [11, 12, 13]
