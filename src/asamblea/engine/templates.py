"""Saved questions: the type, question and agenda of a review, kept to start another one.

Only words are kept: no speakers, files or connection, which belong to each project.
"""

from __future__ import annotations

import json
import sqlite3

from pydantic import BaseModel, Field

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.reviews import MAX_AGENDA_ITEMS, ReviewType


class TemplateError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class TemplateItem(BaseModel):
    # Either may be blank, as in the form: the title is filled in when convening.
    title: str = ""
    description: str = ""


class TemplateInput(BaseModel):
    name: str
    review_type: ReviewType
    question: str = ""
    agenda: list[TemplateItem] = Field(default_factory=list, max_length=MAX_AGENDA_ITEMS)


class Template(TemplateInput):
    id: int
    workspace_id: int


def _from_row(r: sqlite3.Row) -> Template:
    return Template(
        id=r["id"],
        workspace_id=r["workspace_id"],
        name=r["name"],
        review_type=r["review_type"],
        question=r["question"],
        agenda=[TemplateItem(**item) for item in json.loads(r["agenda"])],
    )


def list_templates(conn: sqlite3.Connection, workspace_id: int) -> list[Template]:
    rows = conn.execute(
        "SELECT * FROM review_template WHERE workspace_id = ? ORDER BY name COLLATE NOCASE", (workspace_id,)
    )
    return [_from_row(r) for r in rows]


def get_template(conn: sqlite3.Connection, template_id: int) -> Template:
    row = conn.execute("SELECT * FROM review_template WHERE id = ?", (template_id,)).fetchone()
    if row is None:
        raise LookupError(template_id)
    return _from_row(row)


def save_template(conn: sqlite3.Connection, workspace_id: int, data: TemplateInput) -> Template:
    name = data.name.strip()
    if not name:
        raise TemplateError("name_required")
    if not data.question.strip() and not any(i.title.strip() or i.description.strip() for i in data.agenda):
        raise TemplateError("empty")
    if conn.execute(
        "SELECT 1 FROM review_template WHERE workspace_id = ? AND name = ? COLLATE NOCASE",
        (workspace_id, name),
    ).fetchone():
        raise TemplateError("name_taken", name)
    agenda = [i.model_dump() for i in data.agenda if i.title.strip() or i.description.strip()]
    with transaction(conn):
        template_id = conn.execute(
            "INSERT INTO review_template (workspace_id, name, review_type, question, agenda, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (workspace_id, name, data.review_type, data.question.strip(), json.dumps(agenda), utc_now()),
        ).lastrowid
    return get_template(conn, template_id)


def delete_template(conn: sqlite3.Connection, template_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM review_template WHERE id = ?", (template_id,))
