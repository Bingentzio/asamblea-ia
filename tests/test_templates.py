import pytest

from asamblea.engine import templates, workspaces
from asamblea.engine.templates import TemplateError, TemplateInput, TemplateItem


@pytest.fixture
def workspace_id(db):
    return workspaces.list_workspaces(db)[0].id


def test_a_template_keeps_the_words_of_a_review(db, workspace_id):
    saved = templates.save_template(db, workspace_id, TemplateInput(
        name="Dependencia nueva", review_type="validate_decision", question="¿Añadimos {librería}?",
        agenda=[TemplateItem(description="Añadimos la dependencia."), TemplateItem()],
    ))
    # Blank items are not kept.
    assert [i.description for i in saved.agenda] == ["Añadimos la dependencia."]
    assert [t.name for t in templates.list_templates(db, workspace_id)] == ["Dependencia nueva"]
    templates.delete_template(db, saved.id)
    assert templates.list_templates(db, workspace_id) == []


def test_a_template_needs_a_free_name_and_some_words(db, workspace_id):
    def save(name, question=""):
        return templates.save_template(
            db, workspace_id, TemplateInput(name=name, review_type="code_review", question=question)
        )

    with pytest.raises(TemplateError, match="name_required"):
        save(" ", "x")
    with pytest.raises(TemplateError, match="empty"):
        save("Vacía")
    save("Una", "x")
    with pytest.raises(TemplateError, match="name_taken"):
        save("una", "y")
