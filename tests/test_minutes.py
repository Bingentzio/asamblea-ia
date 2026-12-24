import sqlite3

import pytest

from asamblea.engine import minutes, reviews
from asamblea.engine.minutes import MinutesStateError
from asamblea.engine.runner import ReviewRunner


@pytest.fixture
def finished(db, convene):
    review_id = convene()
    ReviewRunner(db).run(review_id)
    return review_id


def test_draft_shows_result_first_and_warns_it_is_demo(db, finished):
    text = minutes.get_minutes(db, finished)["markdown"]
    assert text.index("## Resultado") < text.index("## Acuerdos por punto") < text.index("## Votación")
    assert "conexión demo" in text
    assert "no mide quién tiene razón" in text


def test_person_vote_is_shown_apart(db, finished):
    item_id = db.execute("SELECT id FROM agenda_item WHERE review_id = ?", (finished,)).fetchone()[0]
    reviews.cast_person_vote(db, finished, item_id, "against", "Prefiero esperar")
    text = minutes.get_minutes(db, finished)["markdown"]
    assert "Tu voto: En contra. Prefiero esperar" in text
    payload = minutes.get_minutes(db, finished)["payload"]
    assert sum(payload["items"][0]["speaker_votes"].values()) == 3  # Never added up.


def test_decision_and_approval(db, finished):
    minutes.decide(db, finished, "accepted", "Los riesgos están acotados")
    minutes.approve(db, finished)
    record = minutes.get_minutes(db, finished)
    assert record["status"] == "approved"
    assert "Estado: Aprobada · Decisión: Aceptada" in record["markdown"]
    assert "Aceptada. Los riesgos están acotados" in record["markdown"]


def test_approved_minutes_never_change(db, finished):
    minutes.approve(db, finished)
    with pytest.raises(MinutesStateError):
        minutes.edit_draft(db, finished, "otro texto")
    with pytest.raises(MinutesStateError):
        minutes.decide(db, finished, "rejected")
    with pytest.raises(reviews.ReviewStateError):
        reviews.cast_person_vote(db, finished, 1, "for")
    # The database refuses it too, whoever tries.
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE minutes SET markdown = 'x' WHERE review_id = ?", (finished,))


def test_hand_edits_are_kept(db, finished):
    minutes.edit_draft(db, finished, "# Mi acta")
    minutes.decide(db, finished, "rejected", "No")
    minutes.approve(db, finished)
    markdown = minutes.get_minutes(db, finished)["markdown"]
    # The person's text is kept whole, under a heading that says what is true now.
    assert markdown.endswith("\n\n# Mi acta")
    heading = markdown.splitlines()[0]
    assert "Acta n.º 1" in heading and "Decisión: Rechazada" in heading and "No" in heading
    assert "Borrador" not in markdown


def test_tasks_are_saved(db, finished):
    count = db.execute("SELECT COUNT(*) FROM task WHERE review_id = ?", (finished,)).fetchone()[0]
    assert count == 2


def test_assessing_an_idea_gives_no_plain_yes_or_no(db, convene):
    review_id = convene(review_type="assess_idea")
    ReviewRunner(db).run(review_id)
    text = minutes.get_minutes(db, review_id)["markdown"]
    for heading in ("Valoración de la idea", "Qué tendría que ser cierto", "Lo más dudoso",
                    "La prueba más barata"):
        assert heading in text


def test_exploring_options_compares_them_in_a_table(db, convene):
    review_id = convene(review_type="explore_options")
    ReviewRunner(db).run(review_id)
    text = minutes.get_minutes(db, review_id)["markdown"]
    assert "## Opciones comparadas" in text
    assert "| Opción | Coste | Riesgo principal | Plazo |" in text
    assert "Hacerlo a mano" in text and "La que el debate prefiere:" in text


def test_minutes_order_follows_the_spec(db, finished):
    text = minutes.get_minutes(db, finished)["markdown"]
    order = ["## Resultado", "## Acuerdos por punto", "## Tareas", "## Votación",
             "## Desacuerdos y opiniones particulares", "## Decisión", "# Anexo: en qué se apoya",
             "## Hallazgos", "## Respaldo", "## Contexto"]
    positions = [text.index(h) for h in order]
    assert positions == sorted(positions)


def test_approved_minutes_are_numbered_in_their_project_and_never_renumbered(db, convene):
    first, second, third = (convene() for _ in range(3))
    for review_id in (first, second, third):
        ReviewRunner(db).run(review_id)
    assert minutes.get_minutes(db, first)["number"] is None  # A draft has no number.

    minutes.approve(db, second)
    minutes.approve(db, first)
    assert minutes.get_minutes(db, second)["number"] == 1  # In the order they are approved.
    assert minutes.get_minutes(db, first)["number"] == 2
    assert minutes.get_minutes(db, first)["markdown"].startswith("# Acta n.º 2: ")

    # Minutes deleted by hand leave a gap: their number is never given again.
    db.execute("INSERT INTO deletion_permit (review_id) VALUES (?)", (first,))
    db.execute("DELETE FROM review WHERE id = ?", (first,))
    db.execute("DELETE FROM deletion_permit")
    minutes.approve(db, third)
    assert minutes.get_minutes(db, third)["number"] == 3


def test_the_spending_line_says_how_much_came_from_the_cache():
    from asamblea.engine.minutes_markdown import spending_line
    from asamblea.engine.spending import Spending

    line = spending_line(Spending(calls=3, input_tokens=40_000, cache_read_tokens=30_000, output_tokens=2_000,
                                  models=["claude-sonnet-5-6"], cost=None, minutes=2))
    # Calls first; what was reread from the cache is not counted as read.
    assert line.startswith("Gasto: 3 llamadas en 2 min · 10 mil tokens leídos y 2 mil escritos")
    assert "30 mil más releídos de la caché" in line
    plain = spending_line(Spending(calls=3, input_tokens=40_000, output_tokens=2_000, models=[],
                                   cost=None, minutes=2))
    assert "caché" not in plain


def test_no_text_key_is_written_twice():
    """A key repeated in the texts silently replaces the first one: the minutes once
    printed a section title where the speakers' names belonged."""
    from importlib import resources

    import yaml

    repeated = []

    class Loader(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in seen:
                repeated.append((key, key_node.start_mark.line + 1))
            seen.add(key)
        return yaml.SafeLoader.construct_mapping(loader, node, deep)

    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    source = (resources.files("asamblea.texts") / "es.yaml").read_text(encoding="utf-8")
    yaml.load(source, Loader)  # noqa: S506 - a SafeLoader subclass
    assert repeated == []


def test_the_minutes_name_the_speakers_in_their_context(db, finished):
    markdown = minutes.get_minutes(db, finished)["markdown"]
    assert "- Ponentes: Miren (Desarrolladora sénior)" in markdown


def test_the_corrected_text_rules_over_the_tasks(db, finished):
    from asamblea.engine import minutes_book

    text = minutes.get_minutes(db, finished)["markdown"]
    listed = minutes.tasks_in(text)
    tasks = "SELECT description, due_date FROM task WHERE review_id = ? ORDER BY id"
    stored = [r[0] for r in db.execute(tasks, (finished,))]
    assert listed and [t["description"] for t in listed] == stored

    # The person crosses the first task out, keeps the rest and adds one with a date.
    gone = stored[0]
    lines = [line for line in text.splitlines() if not (line.startswith("- ") and gone in line)]
    at = lines.index("## Tareas") + 2
    lines.insert(at, "- Avisar al equipo (fecha: 15/01/2027)")
    minutes.edit_draft(db, finished, "\n".join(lines))

    rows = db.execute(tasks, (finished,)).fetchall()
    descriptions = [r["description"] for r in rows]
    assert gone not in descriptions and set(stored[1:]) <= set(descriptions)
    assert ("Avisar al equipo", "2027-01-15") in [tuple(r) for r in rows]  # day first, stored as a date
    shown = minutes.get_minutes(db, finished)["payload"]["secretary"]["tasks"]
    assert [t["description"] for t in shown][0] == "Avisar al equipo" and gone not in str(shown)

    # Once approved, the book follows the same tasks: the one crossed out does not come back.
    minutes.approve(db, finished)
    project = db.execute("SELECT project_id FROM review WHERE id = ?", (finished,)).fetchone()[0]
    from datetime import date

    pending = minutes_book.open_tasks(db, project, date(2027, 2, 1))
    assert gone not in [t.description for t in pending]
    assert [t.description for t in pending if t.overdue] == ["Avisar al equipo"]


def test_a_task_date_that_is_not_a_date_is_dropped():
    from asamblea.engine.schemas import TaskInput

    assert TaskInput(description="x", due_date="15/01/2027").due_date == "2027-01-15"
    assert TaskInput(description="x", due_date="2027-01-15").due_date == "2027-01-15"
    assert TaskInput(description="x", due_date="en enero").due_date is None
