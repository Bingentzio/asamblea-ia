"""The minutes book of a project: its minutes, the tasks still to do and the decisions to
look back on."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Response
from pydantic import BaseModel

from asamblea.engine import minutes_book, workspaces
from asamblea.web.deps import Db, conflict, not_found

router = APIRouter(prefix="/api")


@router.get("/projects/{project_id}/book")
def get_book(db: Db, project_id: int, q: str = "") -> minutes_book.Book:
    try:
        workspaces.get_project(db, project_id)
    except LookupError:
        raise not_found() from None
    return minutes_book.book(db, project_id, q)


class TaskChange(BaseModel):
    done: bool | None = None
    due_date: date | None = None
    # Without this, a missing date leaves the task's date as it is; with it, null clears it.
    change_date: bool = False


@router.put("/tasks/{task_id}", status_code=204, response_class=Response)
def update_task(db: Db, task_id: int, change: TaskChange) -> None:
    due = (change.due_date.isoformat() if change.due_date else None) if change.change_date else ""
    try:
        minutes_book.update_task(db, task_id, done=change.done, due_date=due)
    except minutes_book.TaskNotFound:
        raise not_found() from None


class FollowUpInput(BaseModel):
    check_on: date | None = None
    result: minutes_book.Result = "pending"
    note: str = ""


@router.put("/reviews/{review_id}/follow-up", status_code=204, response_class=Response)
def set_follow_up(db: Db, review_id: int, data: FollowUpInput) -> None:
    follow_up = minutes_book.FollowUp(
        check_on=data.check_on.isoformat() if data.check_on else None, result=data.result, note=data.note
    )
    if db.execute("SELECT 1 FROM review WHERE id = ?", (review_id,)).fetchone() is None:
        raise not_found()
    try:
        minutes_book.set_follow_up(db, review_id, follow_up)
    except minutes_book.FollowUpNotAllowed:
        raise conflict("errors.follow_up_needs_approval") from None
