"""The minutes book of a project: every minutes, the tasks still to do and the decisions
to look back on.

Approved minutes never change. What happens afterwards (a task done, whether a decision
worked) is kept in its own tables, so the book can follow it without touching them.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound
from asamblea.engine.minutes_markdown import owner_name
from asamblea.engine.schemas import iso_date

Result = Literal["pending", "worked", "mixed", "failed"]


class FollowUp(BaseModel):
    """Looking back on a decision: when, and whether it worked."""

    check_on: str | None = None
    result: Result = "pending"
    note: str = ""


class BookEntry(BaseModel):
    review_id: int
    number: int | None  # Only approved minutes have one.
    question: str
    review_type: str
    minutes_status: str  # draft or approved
    decision: str  # accepted, rejected or pending
    headline: str
    date: str  # When it was approved, or drafted: a moment in UTC, shown on the person's day.
    archived: bool
    follow_up: FollowUp | None = None


class TaskEntry(BaseModel):
    id: int
    review_id: int
    number: int | None
    description: str
    owner: str
    due_date: str | None
    overdue: bool


class CheckEntry(BaseModel):
    """A decision whose date to look back on has come, and is still without a result."""

    review_id: int
    number: int | None
    question: str
    check_on: str


class Book(BaseModel):
    entries: list[BookEntry]
    tasks: list[TaskEntry]
    checks: list[CheckEntry]


def _plain(value: str) -> str:
    """Lower case and without accents: "Médico" is found when searching "medico"."""
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def headline(summary: str) -> str:
    """The first sentence of the secretary's summary: the minutes in one line."""
    first = re.match(r".*?[.!?](?=\s)", summary.strip(), re.DOTALL)
    return first.group(0) if first else summary.strip()


def book(conn: sqlite3.Connection, project_id: int, query: str = "", today: date | None = None) -> Book:
    """The project's minutes, newest first; with ``query``, only those that mention it."""
    today = today or date.today()
    rows = conn.execute(
        "SELECT r.id, r.question, r.review_type, r.archived_at IS NOT NULL AS archived,"
        " m.status, m.decision, m.number, m.payload, m.markdown,"
        " COALESCE(m.approved_at, m.created_at) AS day,"
        " f.check_on, f.result, f.note"
        " FROM review r JOIN minutes m ON m.review_id = r.id"
        " LEFT JOIN decision_follow_up f ON f.review_id = r.id"
        " WHERE r.project_id = ? ORDER BY COALESCE(m.approved_at, m.created_at) DESC, r.id DESC",
        (project_id,),
    ).fetchall()
    words = _plain(query).split()
    entries = []
    for r in rows:
        if words and not all(w in _plain(r["question"] + "\n" + r["markdown"]) for w in words):
            continue
        summary = json.loads(r["payload"]).get("secretary", {}).get("summary", "")
        has_follow_up = r["check_on"] is not None or (r["result"] or "pending") != "pending"
        entries.append(
            BookEntry(
                review_id=r["id"],
                number=r["number"],
                question=r["question"],
                review_type=r["review_type"],
                minutes_status=r["status"],
                decision=r["decision"],
                headline=headline(summary),
                date=r["day"],
                archived=bool(r["archived"]),
                follow_up=FollowUp(check_on=r["check_on"], result=r["result"], note=r["note"])
                if has_follow_up
                else None,
            )
        )
    return Book(entries=entries, tasks=open_tasks(conn, project_id, today), checks=_checks(rows, today))


def open_tasks(conn: sqlite3.Connection, project_id: int, today: date) -> list[TaskEntry]:
    """Tasks not done, of minutes that are not archived: overdue first, then by date."""
    rows = conn.execute(
        "SELECT t.id, t.review_id, t.description, t.owner, t.due_date, m.number, m.payload"
        " FROM task t JOIN review r ON r.id = t.review_id JOIN minutes m ON m.review_id = r.id"
        " WHERE r.project_id = ? AND t.done = 0 AND r.archived_at IS NULL AND m.status = 'approved'",
        (project_id,),
    ).fetchall()
    tasks = []
    for r in rows:
        names = json.loads(r["payload"]).get("speakers", {})
        tasks.append(
            TaskEntry(
                id=r["id"],
                review_id=r["review_id"],
                number=r["number"],
                description=r["description"],
                owner=owner_name(r["owner"], names) if r["owner"] else "",
                due_date=r["due_date"],
                overdue=(iso_date(r["due_date"]) or "9999") < today.isoformat(),
            )
        )
    # Overdue first; then those with a date, soonest first; those without one, last.
    return sorted(tasks, key=lambda t: (not t.overdue, t.due_date is None, t.due_date or "", t.id))


def _checks(rows: list[sqlite3.Row], today: date) -> list[CheckEntry]:
    due = [
        CheckEntry(review_id=r["id"], number=r["number"], question=r["question"], check_on=r["check_on"])
        for r in rows
        if r["check_on"] and r["check_on"] <= today.isoformat() and r["result"] == "pending"
        and not r["archived"]
    ]
    return sorted(due, key=lambda c: c.check_on)


class TaskNotFound(NotFound):
    pass


def update_task(
    conn: sqlite3.Connection, task_id: int, *, done: bool | None = None, due_date: str | None = ""
) -> None:
    """Mark a task done (or not) and change its date. ``due_date=""`` leaves it as it is."""
    with transaction(conn):
        if conn.execute("SELECT 1 FROM task WHERE id = ?", (task_id,)).fetchone() is None:
            raise TaskNotFound(task_id)
        if done is not None:
            conn.execute("UPDATE task SET done = ? WHERE id = ?", (int(done), task_id))
        if due_date != "":
            conn.execute("UPDATE task SET due_date = ? WHERE id = ?", (due_date or None, task_id))


class FollowUpNotAllowed(ValueError):
    """Only approved minutes have a decision to look back on."""


def set_follow_up(conn: sqlite3.Connection, review_id: int, follow_up: FollowUp) -> None:
    with transaction(conn):
        row = conn.execute("SELECT status FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
        if row is None or row["status"] != "approved":
            raise FollowUpNotAllowed(review_id)
        conn.execute(
            "INSERT INTO decision_follow_up (review_id, check_on, result, note, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT (review_id) DO UPDATE SET"
            " check_on = excluded.check_on, result = excluded.result, note = excluded.note,"
            " updated_at = excluded.updated_at",
            (review_id, follow_up.check_on or None, follow_up.result, follow_up.note.strip(), utc_now()),
        )
