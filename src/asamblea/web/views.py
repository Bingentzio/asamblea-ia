"""What the interface needs to draw a review, built from the engine's state.

File contents stay on the server: the interface only needs their names.
"""

from __future__ import annotations

import sqlite3
from typing import Literal

from pydantic import BaseModel

from asamblea.engine import effort, minutes, moderator
from asamblea.engine.connections import kind_of
from asamblea.engine.reviews import estimate_calls
from asamblea.engine.spending import Spending, review_spending
from asamblea.engine.state import (
    AgendaItem,
    AmendmentRecord,
    PersonNote,
    ReviewState,
    StatementRecord,
    VoteRecord,
    load_review,
)

# "reading": the deep reading is being made; "read": it is done and the person decides.
Phase = Literal["reading", "read", "initial_reports", "proposal", "rounds", "minutes", "done"]


class SpeakerView(BaseModel):
    id: str
    name: str
    role: str
    title: str
    category: str
    # Shown when the person points at or taps a face.
    concerns: str
    review_focus: list[str]
    # Only to draw the face in the browser; never sent to a model.
    face_seed: str
    face_style: str = ""
    # What the speaker's card says they consult and speak with: as frozen when convened.
    reads: list[str] = ["all"]
    web: bool = False
    model: str = ""


class ItemView(AgendaItem):
    proposal: str | None
    # Texts added by incorporated amendments, to mark them in the proposal.
    amended_texts: list[str]
    outcome: str | None
    speaker_votes: dict[str, int]


class FindingView(BaseModel):
    """A claim of the reports or the debate, with what the others made of it."""

    number: int
    # The agenda item's number.
    position: int
    text: str
    round: int
    raised_by: list[str]
    confirmed_by: list[str]
    qualified_by: list[str]
    rebutted_by: list[str]
    seen_by_one: bool
    # Of a deep reading: how its citations fared, by status.
    citations: dict[str, int] = {}


class ReviewView(BaseModel):
    id: int
    project_id: int
    question: str
    review_type: str
    # "demo", "claude_code"...: the page marks demo answers as such.
    connection_kind: str | None
    status: str
    stop_reason: str | None
    # Hidden from the project's list; nothing deleted.
    archived: bool
    adjourned: bool
    # Why rounds were skipped (unanimous_reports, nothing_new), if they were.
    closed_early: str | None = None
    is_running: bool
    phase: Phase
    current_round: int | None
    rounds_planned: int
    rounds_allowed: int
    pause_between_rounds: bool
    calls_made: int
    max_calls: int | None
    estimated_calls: int
    # It starts with a deep reading; and what the reading said, once done.
    deep_reading: bool = False
    reading: dict | None = None
    # The hours of the plan and the amendments, added up without AI; None if nothing to add.
    effort: dict | None = None
    # The same sum as sentences, written once for the room and the minutes.
    effort_lines: list[str] = []
    items: list[ItemView]
    speakers: list[SpeakerView]
    statements: list[StatementRecord]
    findings: list[FindingView] = []
    amendments: list[AmendmentRecord]
    votes: list[VoteRecord]
    notes: list[PersonNote]
    files: list[str]
    # Of ``files``, those speakers could open but that did not go whole.
    files_on_request: list[str]
    context_left_out: list[str]
    spending: Spending | None = None


def phase_of(state: ReviewState) -> tuple[Phase, int | None]:
    if state.status == "approved":
        return "done", None
    if state.status == "minutes_draft":
        return "minutes", None
    if state.deep_reading:
        if state.reading is None:
            return "reading", None
        if state.rounds_allowed < 1:
            return "read", None  # The reading is done; the person decides whether to go on.
    else:
        if len(state.statements_in(0)) < len(state.speakers):
            return "initial_reports", None
        if not state.proposals:
            return "proposal", None
    done = state.last_completed_round
    if done >= state.rounds_planned:
        return "minutes", None
    return "rounds", done + 1


def load_view(conn: sqlite3.Connection, review_id: int, is_running: bool) -> ReviewView:
    """Everything the page draws for a review. Raises LookupError if it does not exist."""
    state = load_review(conn, review_id, with_contents=False)  # it is read after every event
    # A removed connection gives None: the page just does not mark it as demo.
    view = review_view(state, is_running, kind_of(conn, state.connection_id))
    view.spending = review_spending(conn, review_id)
    return view


def review_view(state: ReviewState, is_running: bool, connection_kind: str | None = None) -> ReviewView:
    phase, current_round = phase_of(state)
    voted = phase in ("minutes", "done")
    work = effort.summary(state)
    items = []
    for item in state.items:
        items.append(
            ItemView(
                **item.model_dump(),
                proposal=state.proposals.get(item.id),
                amended_texts=[
                    a.new_text for a in state.amendments
                    if a.agenda_item_id == item.id and a.status == "incorporated"
                ],
                outcome=moderator.item_outcome(state, item.id) if voted else None,
                speaker_votes=moderator.tally(state, item.id),
            )
        )
    return ReviewView(
        id=state.id,
        project_id=state.project_id,
        question=state.question,
        review_type=state.review_type,
        connection_kind=connection_kind,
        status=state.status,
        stop_reason=state.stop_reason,
        archived=state.archived,
        adjourned=state.adjourned,
        closed_early=state.closed_early,
        is_running=is_running,
        phase=phase,
        current_round=current_round,
        rounds_planned=state.rounds_planned,
        rounds_allowed=state.rounds_allowed,
        pause_between_rounds=state.pause_between_rounds,
        calls_made=state.calls_made,
        max_calls=state.max_calls,
        estimated_calls=estimate_calls(
            len(state.speakers), state.rounds_planned, state.review_type, state.deep_reading
        ),
        deep_reading=state.deep_reading,
        reading=state.reading,
        effort=work,
        effort_lines=minutes.effort_lines(work) if work else [],
        items=items,
        speakers=[
            SpeakerView(**p.model_dump(include=set(SpeakerView.model_fields))) for p in state.speakers
        ],
        statements=state.statements,
        findings=[FindingView(**f) for f in moderator.findings_summary(state)],
        amendments=state.amendments,
        votes=state.votes,
        notes=state.notes,
        files=list(state.files),
        files_on_request=state.files_on_request,
        context_left_out=state.context_left_out,
    )
