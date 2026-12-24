from datetime import date

import pytest

from asamblea.engine import minutes, minutes_book
from asamblea.engine.minutes_book import FollowUp
from asamblea.engine.runner import ReviewRunner


@pytest.fixture
def finished(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    return review_id


def _project(db, review_id):
    return db.execute("SELECT project_id FROM review WHERE id = ?", (review_id,)).fetchone()[0]


def test_the_book_lists_minutes_with_their_number_and_one_line(db, finished):
    project = _project(db, finished)
    [draft] = minutes_book.book(db, project).entries
    assert draft.number is None and draft.minutes_status == "draft" and draft.headline
    assert "\n" not in draft.headline
    minutes.approve(db, finished)
    [approved] = minutes_book.book(db, project).entries
    assert approved.number == 1 and approved.minutes_status == "approved"


def test_search_ignores_case_and_accents(db, finished):
    project = _project(db, finished)
    question = minutes_book.book(db, project).entries[0].question
    word = question.split()[1].upper()
    assert minutes_book.book(db, project, word).entries
    assert not minutes_book.book(db, project, "palabraquenoesta").entries
    assert minutes_book._plain("Médico ÁRBOL") == "medico arbol"


def test_only_approved_minutes_bring_tasks_and_overdue_ones_come_first(db, finished):
    project = _project(db, finished)
    assert minutes_book.book(db, project).tasks == []  # A draft may still change.
    minutes.approve(db, finished)
    tasks = minutes_book.book(db, project).tasks
    assert tasks
    first, *_ = tasks
    minutes_book.update_task(db, tasks[-1].id, due_date="2026-01-01")
    late = minutes_book.book(db, project, today=date(2026, 6, 1)).tasks
    assert late[0].id == tasks[-1].id and late[0].overdue
    minutes_book.update_task(db, first.id, done=True)
    assert first.id not in [t.id for t in minutes_book.book(db, project).tasks]


def test_a_task_date_can_be_cleared(db, finished):
    minutes.approve(db, finished)
    [task, *_] = minutes_book.book(db, _project(db, finished)).tasks
    minutes_book.update_task(db, task.id, due_date="2027-03-01")
    minutes_book.update_task(db, task.id, due_date=None)
    assert db.execute("SELECT due_date FROM task WHERE id = ?", (task.id,)).fetchone()[0] is None


def test_a_decision_is_looked_back_on_without_touching_the_minutes(db, finished):
    project = _project(db, finished)
    with pytest.raises(minutes_book.FollowUpNotAllowed):
        minutes_book.set_follow_up(db, finished, FollowUp(check_on="2027-03-01"))
    minutes.approve(db, finished)
    before = minutes.get_minutes(db, finished)["markdown"]
    minutes_book.set_follow_up(db, finished, FollowUp(check_on="2027-03-01"))
    assert minutes_book.book(db, project, today=date(2027, 2, 1)).checks == []
    [due] = minutes_book.book(db, project, today=date(2027, 3, 1)).checks
    assert due.review_id == finished
    minutes_book.set_follow_up(db, finished, FollowUp(check_on="2027-03-01", result="worked", note="Bien"))
    book = minutes_book.book(db, project, today=date(2027, 3, 2))
    assert book.checks == [] and book.entries[0].follow_up.result == "worked"
    assert minutes.get_minutes(db, finished)["markdown"] == before


def test_the_headline_is_the_first_sentence_whatever_ends_it():
    from asamblea.engine.minutes_book import headline

    assert headline("¿Se sostiene? No del todo. Faltan pruebas.") == "¿Se sostiene?"
    assert headline("Se aprueba con cambios. ¿Y después?") == "Se aprueba con cambios."
    assert headline("Cuesta 2.5 horas. Nada más.") == "Cuesta 2.5 horas."
    assert headline("Sin punto final") == "Sin punto final"
