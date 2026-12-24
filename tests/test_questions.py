import pytest

from asamblea.engine import questions
from asamblea.engine.connections.demo import DemoProvider
from asamblea.engine.questions import QuestionError
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.schemas import ModelOutputError
from asamblea.engine.spending import review_spending


@pytest.fixture
def finished(db, convene):
    review_id = convene(rounds=1)
    ReviewRunner(db).run(review_id)
    return review_id


def test_a_participant_answers_in_their_role(db, finished):
    question_id = questions.add_question(db, finished, "security", "¿Qué te haría cambiar de opinión?")
    answered = questions.answer_question(db, DemoProvider(), question_id)
    assert answered.status == "answered"
    assert [a.profile_id for a in answered.answers] == ["security"]
    _, request, _ = questions.build_request(db, question_id)
    # The question, the debate and the role; never the files (one cheap call).
    assert "¿Qué te haría cambiar de opinión?" in request.prompt and "Debate so far" in request.prompt
    assert request.read_files is False and request.speaker_id == "security"


def test_everyone_answers_side_by_side_in_one_call(db, finished):
    calls = db.execute("SELECT COUNT(*) FROM call_log WHERE review_id = ?", (finished,)).fetchone()[0]
    question_id = questions.add_question(db, finished, "all", "¿Qué haríais primero?")
    answered = questions.answer_question(db, DemoProvider(), question_id)
    assert [a.profile_id for a in answered.answers] == ["senior-developer", "security", "qa"]
    after = db.execute("SELECT COUNT(*) FROM call_log WHERE review_id = ?", (finished,)).fetchone()[0]
    assert after == calls + 1
    # Spent, and in the review's spending; the debate's count does not move.
    assert review_spending(db, finished).calls == after


def test_the_secretary_knows_the_minutes_and_earlier_questions(db, finished):
    first = questions.add_question(db, finished, "qa", "¿Por qué?")
    questions.answer_question(db, DemoProvider(), first)
    second = questions.add_question(db, finished, "secretary", "¿Cuál fue el mayor desacuerdo?")
    _, request, _ = questions.build_request(db, second)
    assert "The minutes:" in request.prompt and "¿Por qué?" in request.prompt
    assert questions.answer_question(db, DemoProvider(), second).answers[0].profile_id is None


def test_questions_wait_for_the_end_and_are_limited(db, convene, finished, monkeypatch):
    with pytest.raises(QuestionError, match="not_yet"):
        questions.add_question(db, convene(), "qa", "¿Ya?")
    with pytest.raises(QuestionError, match="unknown_target"):
        questions.add_question(db, finished, "end-user", "¿Y tú?")
    with pytest.raises(QuestionError, match="empty"):
        questions.add_question(db, finished, "qa", "  ")
    monkeypatch.setattr(questions, "MAX_QUESTIONS", 1)
    questions.add_question(db, finished, "qa", "Una")
    with pytest.raises(QuestionError, match="too_many"):
        questions.add_question(db, finished, "qa", "Dos")


def test_an_unreadable_answer_marks_the_question_as_failed(db, finished):
    class Garbled(DemoProvider):
        def complete(self, request):
            return super().complete(request).model_copy(update={"text": "no es JSON"})

    question_id = questions.add_question(db, finished, "qa", "¿Por qué?")
    with pytest.raises(ModelOutputError):
        questions.answer_question(db, Garbled(), question_id)
    [failed] = questions.list_questions(db, finished)
    assert failed.status == "failed" and failed.error


def test_a_question_that_fails_at_the_provider_is_still_on_record(db, finished):
    from asamblea.engine.connections.base import ProviderError

    class Down(DemoProvider):
        def complete(self, request):
            raise ProviderError("usage limit reached")

    before = db.execute("SELECT COUNT(*) FROM call_log WHERE review_id = ?", (finished,)).fetchone()[0]
    question_id = questions.add_question(db, finished, "qa", "¿Por qué?")
    with pytest.raises(ProviderError):
        questions.answer_question(db, Down(), question_id)
    logged = db.execute(
        "SELECT response FROM call_log WHERE review_id = ? ORDER BY id DESC", (finished,)
    ).fetchall()
    assert len(logged) == before + 1 and logged[0][0] == "[error] usage limit reached"
    assert questions.list_questions(db, finished)[0].status == "failed"
