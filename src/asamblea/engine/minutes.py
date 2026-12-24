"""Minutes: the draft, the person's decision and the approval.

The secretary's answer (``MinutesDraft``) is combined with what the engine
computed without AI (votes, outcome per item, objections, amendments, citation
checks) into a payload. ``minutes_markdown`` turns that payload into text.

The draft is regenerated when the person votes or decides, until they edit the
text by hand. Approved minutes never change; the database enforces it too.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date
from typing import Literal

from asamblea.engine import effort, moderator
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound
from asamblea.engine.minutes_markdown import attention_items, render_markdown
from asamblea.engine.schemas import MinutesDraft, MinutesItem, TaskInput, iso_date
from asamblea.engine.spending import review_spending
from asamblea.engine.state import ReviewState, load_review
from asamblea.texts import text

Decision = Literal["accepted", "rejected", "pending"]

# "(responsable: X, fecha: Y)" at the end of a task line.
_TASK_TAIL = re.compile(r"\s*\(([^()]*)\)$")


class MinutesStateError(RuntimeError):
    pass


# --- payload: what the minutes say, as data ------------------------------------------------


def build_payload(state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]) -> dict:
    # The secretary names items by their number on the agenda.
    by_item = {agenda.id: i for i in draft.items if (agenda := state.item_at(i.item))}
    items = []
    for item in state.items:
        objections = moderator.unanswered_objections(state, item.id)
        secretary = by_item.get(item.id)
        outcome = outcomes.get(item.id, moderator.item_outcome(state, item.id))
        # A verdict comes from the vote: a reading nobody debated has none.
        validating = state.review_type == "validate_decision" and bool(state.statements)
        items.append(
            {
                "id": item.id,
                "position": item.position,
                "title": item.title,
                "final_proposal": state.proposals.get(item.id, ""),
                "outcome": outcome,
                # Only when validating: the decision as it was taken, and whether it holds.
                "verdict": moderator.decision_verdict(state, item.id, outcome) if validating else None,
                "original_proposal": state.original_proposals.get(item.id, ""),
                "agreement": secretary.agreement if secretary else "",
                "answer": secretary.answer if secretary else "",
                "what_would_change_minds": secretary.what_would_change_minds if secretary else [],
                "fails_if_unchanged": secretary.fails_if_unchanged if secretary and validating else [],
                "speaker_votes": moderator.tally(state, item.id, "speaker"),
                "not_voted": _not_voted(state, item.id),
                "votes": [
                    {**v.model_dump(), "preferred": _preferred_alternatives(state, item.id, v.voter_id)}
                    for v in state.votes
                    if v.agenda_item_id == item.id and v.voter_kind == "speaker"
                ],
                "objections": [
                    {"profile_id": o.profile_id, "round": o.round, "reason": o.stance.reason}
                    for o in objections
                ],
                "incorporated": [
                    a.model_dump() for a in state.amendments
                    if a.agenda_item_id == item.id and a.status == "incorporated"
                ],
                "alternatives": [
                    a.model_dump() for a in state.amendments
                    if a.agenda_item_id == item.id and a.status == "alternative"
                ],
            }
        )
    evidence = [e for s in state.statements for st in s.all_stances for e in st.evidence]
    evidence += [e for f in state.findings for e in f.evidence]  # The deep reading's citations.
    return {
        "secretary": draft.model_dump(),
        "items": items,
        "evidence_basis": dict(Counter(e.basis for e in evidence)),
        "citation_status": dict(Counter(e.check_status for e in evidence if e.check_status)),
        "findings": moderator.findings_summary(state),
        "contribution": moderator.debate_contribution(state),
        # The deep reading the review started with, and whether nobody debated it.
        "reading": state.reading,
        "read_only": bool(state.reading) and not state.statements,
        # The hours of the plan and the amendments, added up, against those available.
        "effort": effort.summary(state),
        # What each speaker brought of their own, and who looked at the same things.
        "speakers_contribution": moderator.speaker_contributions(state),
        # Files sent that nothing cites: where the review leaves no trace.
        "uncited_files": moderator.uncited_files(state),
        "speakers": {p.id: p.label for p in state.speakers},
        "files_sent": len(state.files),
        # Ticked by the person and not sent because they did not fit: nobody read them.
        "files_left_out": list(state.context_left_out),
        "files_on_request": len(state.files_on_request),
        "code_commits": state.code_commits,
    }


def _preferred_alternatives(state: ReviewState, agenda_item_id: int, voter_id: str) -> list[int]:
    """Amendments left out of the final text that the voter still backed at the end.

    A vote is on the final text; this shows when the voter wanted another one. Backing an
    amendment that went in later, or objecting to this one, means they changed their mind.
    """
    on_item = [a for a in state.amendments if a.agenda_item_id == agenda_item_id]
    backed_winner = max(
        (a.backed_since.get(voter_id, -1) for a in on_item if a.status == "incorporated"), default=-1
    )
    return [
        a.number for a in on_item
        if a.status == "alternative" and a.backed_since.get(voter_id, -1) > backed_winner
    ]


def save_draft(
    conn: sqlite3.Connection, state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]
) -> None:
    """Store the draft and its tasks. Must run inside the caller's transaction."""
    payload = build_payload(state, draft, outcomes)
    # Every call is logged before the minutes are saved, the secretary's included.
    spending = review_spending(conn, state.id)
    payload["is_demo"] = spending.is_demo
    payload["spending"] = spending.model_dump()
    markdown = render_markdown(state, payload, decision="pending", decision_reason="")
    conn.execute(
        "INSERT INTO minutes (review_id, payload, markdown, created_at) VALUES (?, ?, ?, ?)",
        (state.id, json.dumps(payload, ensure_ascii=False), markdown, utc_now()),
    )
    for task in draft.tasks:
        agenda = state.item_at(task.item) if task.item is not None else None
        conn.execute(
            "INSERT INTO task (review_id, agenda_item_id, description, owner, due_date, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                state.id,
                agenda.id if agenda else None,
                task.description,
                task.owner,
                task.due_date,
                utc_now(),
            ),
        )


def draft_from_reading(state: ReviewState) -> MinutesDraft:
    """The minutes of a deep reading that did not go to the assembly: what the reading
    said, as it said it. No AI: nothing is rewritten."""
    read = state.reading or {}
    verdicts = {v["item"]: v.get("verdict", "") for v in read.get("verdicts", [])}
    return MinutesDraft(
        summary=read.get("summary", ""),
        confidence="medium",
        confidence_reason=text("minutes.read_only_confidence"),
        items=[
            MinutesItem(item=item.position, agreement=verdicts.get(item.position, ""))
            for item in state.items
        ],
        tasks=[
            TaskInput(
                description=step["step"] + (f" ({step['effort']})" if step.get("effort") else "")
            )
            for step in read.get("plan", [])
        ],
        assumptions_to_check=list(read.get("assumptions", [])),
    )


def keep_reading(conn: sqlite3.Connection, review_id: int) -> None:
    """The person keeps the deep reading and does not take it to the assembly: its minutes
    are written from the reading alone, without another call."""
    with transaction(conn):
        state = load_review(conn, review_id)
        if not (state.status == "awaiting_person" and state.reading and not state.statements):
            raise MinutesStateError("There is no deep reading waiting for the person")
        outcomes = {item.id: moderator.item_outcome(state, item.id) for item in state.items}
        save_draft(conn, state, draft_from_reading(state), outcomes)
        conn.execute(
            "UPDATE review SET status = 'minutes_draft', updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )


def _not_voted(state: ReviewState, agenda_item_id: int) -> list[str]:
    """Speakers who gave no vote on an item, once the assembly voted at all."""
    votes = [v for v in state.votes if v.voter_kind == "speaker"]
    if not votes:
        return []
    voted = {v.voter_id for v in votes if v.agenda_item_id == agenda_item_id}
    return [p.id for p in state.speakers if p.id not in voted]


# --- what the person does with the draft ------------------------------------------------------


class MinutesNotReady(NotFound):
    text_key = "errors.minutes_not_ready"


def _row(conn: sqlite3.Connection, review_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None:
        raise MinutesNotReady(review_id)
    return row


def _require_draft(row: sqlite3.Row) -> None:
    if row["status"] == "approved":
        raise MinutesStateError("Approved minutes cannot be changed; convene another review")


# Every action below checks the state inside its own transaction, so two requests
# at once cannot both pass the check: the second sees the first one's change.


def refresh_markdown(conn: sqlite3.Connection, review_id: int) -> None:
    """Re-render the draft (after a vote or decision), unless it was edited by hand.

    Call it inside a transaction, with the change that makes the text out of date.
    """
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None or row["status"] == "approved" or row["is_edited"]:
        return
    state = load_review(conn, review_id)
    markdown = render_markdown(
        state, json.loads(row["payload"]), row["decision"], row["decision_reason"]
    )
    conn.execute("UPDATE minutes SET markdown = ? WHERE id = ?", (markdown, row["id"]))


def edit_draft(conn: sqlite3.Connection, review_id: int, markdown: str) -> None:
    """The person corrects the draft by hand. From then on it is not regenerated.

    The corrected text rules: the tasks kept as data (the ones the minutes book
    follows) become those listed under its tasks heading, so a task crossed out of
    the text does not come back as pending."""
    with transaction(conn):
        row = _row(conn, review_id)
        _require_draft(row)
        payload = json.loads(row["payload"])
        payload["secretary"]["tasks"] = _sync_tasks(conn, review_id, payload, markdown)
        conn.execute(
            "UPDATE minutes SET markdown = ?, payload = ?, is_edited = 1 WHERE review_id = ?",
            (markdown, json.dumps(payload, ensure_ascii=False), review_id),
        )


def tasks_in(markdown: str) -> list[dict]:
    """The tasks a minutes text lists: the bullets under its tasks heading. Each comes
    back with its description and, when the bullet ends with them as the app writes
    them, its owner and date."""
    heading = f"## {text('minutes.tasks')}".casefold()
    owner_label = text("minutes.task_owner", owner="")
    due_label = text("minutes.task_due", date="")
    found, inside = [], False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            inside = stripped.casefold() == heading
            continue
        if not inside or stripped[:2] not in ("- ", "* "):
            continue
        task = {"description": stripped[2:].strip(), "owner": "", "due_date": None}
        whole = task["description"]
        tail = _TASK_TAIL.search(task["description"])
        parts = [p.strip() for p in tail.group(1).split(",")] if tail else []
        if parts and all(p.startswith((owner_label, due_label)) for p in parts):
            task["description"] = task["description"][: tail.start()].rstrip()
            for part in parts:
                if part.startswith(owner_label):
                    task["owner"] = part[len(owner_label):].strip()
                else:
                    task["due_date"] = iso_date(part[len(due_label):])
        if task["description"] and task["description"] != text("minutes.none"):
            found.append({**task, "line": whole})
    return found


def _sync_tasks(conn: sqlite3.Connection, review_id: int, payload: dict, markdown: str) -> list[dict]:
    """Make the stored tasks those of the corrected text. A task whose words are kept
    stays the same row (with its agenda item and owner); one that is gone is deleted;
    a new line is a new task. Returns the list for the payload, in the text's order."""
    rows = conn.execute(
        "SELECT id, description, due_date FROM task WHERE review_id = ? ORDER BY id", (review_id,)
    ).fetchall()
    unused = {r["id"]: r for r in rows}
    before = {t["description"]: t for t in payload["secretary"].get("tasks", [])}
    result = []
    for task in tasks_in(markdown):
        line = task.pop("line")
        same = next(
            (
                r
                for r in unused.values()
                # The owner's name can carry brackets of its own, so the line as written counts too.
                if r["description"] == task["description"] or line.startswith(r["description"] + " (")
            ),
            None,
        )
        if same is not None:
            del unused[same["id"]]
            kept = dict(before.get(same["description"], {**task, "description": same["description"]}))
            if task["due_date"] and task["due_date"] != same["due_date"]:
                conn.execute("UPDATE task SET due_date = ? WHERE id = ?", (task["due_date"], same["id"]))
                kept["due_date"] = task["due_date"]
            result.append(kept)
            continue
        conn.execute(
            "INSERT INTO task (review_id, description, owner, due_date, created_at) VALUES (?, ?, ?, ?, ?)",
            (review_id, task["description"], task["owner"], task["due_date"], utc_now()),
        )
        result.append({**task, "item": None})
    conn.executemany("DELETE FROM task WHERE id = ?", [(task_id,) for task_id in unused])
    return result


def decide(conn: sqlite3.Connection, review_id: int, decision: Decision, reason: str = "") -> None:
    """The person's decision: accepted, rejected or pending, with the reason."""
    with transaction(conn):
        _require_draft(_row(conn, review_id))
        conn.execute(
            "UPDATE minutes SET decision = ?, decision_reason = ? WHERE review_id = ?",
            (decision, reason, review_id),
        )
        refresh_markdown(conn, review_id)


def approve(conn: sqlite3.Connection, review_id: int) -> None:
    """Approve the minutes and give them the next number of their project's minutes
    book. After this nothing in them can change."""
    with transaction(conn):
        row = _row(conn, review_id)
        _require_draft(row)
        state = load_review(conn, review_id)
        conn.execute(
            "UPDATE project SET last_minutes_number = last_minutes_number + 1 WHERE id = ?",
            (state.project_id,),
        )
        number = conn.execute(
            "SELECT last_minutes_number FROM project WHERE id = ?", (state.project_id,)
        ).fetchone()[0]
        if row["is_edited"]:
            # The person's own text is kept as they left it, under a heading written now:
            # whatever it still says of "draft" or "pending", the minutes say what is true.
            reason = f" {row['decision_reason']}" if row["decision_reason"] else ""
            markdown = "> " + text(
                "minutes.edited_heading", number=number, date=date.today().isoformat(),
                decision=text(f"decisions.{row['decision']}"),
            ) + reason + "\n\n" + row["markdown"]
        else:
            # Render once more so the text says "approved" and carries the number.
            markdown = render_markdown(
                state, json.loads(row["payload"]), row["decision"], row["decision_reason"], number=number
            )
        conn.execute(
            "UPDATE review SET status = 'approved', updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )
        conn.execute(
            "UPDATE minutes SET markdown = ?, status = 'approved', approved_at = ?, number = ? WHERE id = ?",
            (markdown, utc_now(), number, row["id"]),
        )


def get_minutes(conn: sqlite3.Connection, review_id: int) -> dict:
    row = _row(conn, review_id)
    return {
        "status": row["status"],
        "markdown": row["markdown"],
        "payload": (payload := json.loads(row["payload"])),
        "attention": attention_items(payload),
        "decision": row["decision"],
        "decision_reason": row["decision_reason"],
        "is_edited": bool(row["is_edited"]),
        "approved_at": row["approved_at"],
        "number": row["number"],
    }
