"""Convening, running and following a review, and what the person does with it."""

from __future__ import annotations

import asyncio
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from asamblea.engine import minutes, profiles, reviews, tags
from asamblea.engine.connections import get_connection
from asamblea.engine.export import export_call_log
from asamblea.engine.state import load_review
from asamblea.texts import text
from asamblea.web.deps import Db, Jobs, conflict, not_found
from asamblea.web.jobs import ReviewBusy
from asamblea.web.views import ReviewView, review_view

router = APIRouter(prefix="/api")

KEEPALIVE_SECONDS = 15


def _state(db, review_id: int):
    try:
        return load_review(db, review_id)
    except LookupError:
        raise not_found() from None


def _view(db, jobs, review_id: int) -> ReviewView:
    state = _state(db, review_id)
    kind = None
    if state.connection_id is not None:
        try:
            kind = get_connection(db, state.connection_id).kind
        except LookupError:
            pass
    return review_view(state, jobs.is_running(review_id), kind)


# --- before convening ---------------------------------------------------------------


class PreviewInput(BaseModel):
    review_type: reviews.ReviewType
    speaker_ids: list[str]
    rounds: int = reviews.DEFAULT_ROUNDS


class MissingViewpoint(BaseModel):
    slug: str
    label: str


class Preview(BaseModel):
    estimated_calls: int
    missing_viewpoints: list[MissingViewpoint]
    recommended_speakers: tuple[int, int] = reviews.RECOMMENDED_SPEAKERS
    max_speakers: int = reviews.MAX_SPEAKERS


@router.post("/reviews/preview")
def preview(db: Db, data: PreviewInput) -> Preview:
    """Estimate and quorum for a draft convocation. Changes nothing."""
    found = []
    for pid in data.speaker_ids:
        try:
            found.append(profiles.get_profile(db, pid))
        except profiles.ProfileNotFound:
            continue
    labels = {t.slug: t.label for t in tags.list_tags(db)}
    return Preview(
        estimated_calls=reviews.estimate_calls(len(found), data.rounds, data.review_type),
        missing_viewpoints=[
            MissingViewpoint(slug=s, label=labels.get(s, s))
            for s in reviews.quorum_warnings(data.review_type, found)
        ],
    )


@router.post("/reviews", status_code=201)
def convene(db: Db, jobs: Jobs, data: reviews.ConveneRequest) -> ReviewView:
    """Convene and start the review straight away."""
    try:
        review_id = reviews.convene(db, data)
    except reviews.ProjectNotFound:
        raise not_found() from None
    except reviews.ConveneError as error:
        raise HTTPException(
            422, detail={"code": error.code, "message": text(f"errors.convene.{error.code}")}
        ) from None
    jobs.start(review_id)
    return _view(db, jobs, review_id)


# --- following it -----------------------------------------------------------------------


@router.get("/reviews/{review_id}")
def get_review(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    return _view(db, jobs, review_id)


@router.get("/reviews/{review_id}/events")
async def events(request: Request, review_id: int) -> StreamingResponse:
    """Live view (SSE). Each event says what happened; the page then reloads the review."""
    broker = request.app.state.broker
    queue = broker.subscribe(review_id)

    async def stream():
        try:
            yield _sse({"type": "connected", "review_id": review_id})
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SECONDS)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _sse(event)
        finally:
            broker.unsubscribe(review_id, queue)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


def _sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/reviews/{review_id}/run")
def run(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    """Resume a review (after an interruption, for example). Does nothing if it is running."""
    _state(db, review_id)
    jobs.start(review_id)
    return _view(db, jobs, review_id)


# --- the person, between rounds ------------------------------------------------------------


class FloorInput(BaseModel):
    text: str
    kind: Literal["information", "correction"] = "information"


def _person_action(db, jobs, review_id: int, action) -> ReviewView:
    """What the person does while the review is still: it cannot start in the meantime."""
    _state(db, review_id)
    try:
        with jobs.idle(review_id):
            action()
    except ReviewBusy:
        raise conflict("errors.review_running") from None
    except reviews.ReviewStateError:
        raise conflict("errors.review_wrong_moment") from None
    return _view(db, jobs, review_id)


@router.post("/reviews/{review_id}/floor")
def ask_for_the_floor(db: Db, jobs: Jobs, review_id: int, data: FloorInput) -> ReviewView:
    return _person_action(
        db, jobs, review_id, lambda: reviews.ask_for_the_floor(db, review_id, data.text, data.kind)
    )


@router.post("/reviews/{review_id}/continue")
def continue_review(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    view = _person_action(db, jobs, review_id, lambda: reviews.continue_review(db, review_id))
    jobs.start(review_id)
    return view


@router.post("/reviews/{review_id}/adjourn")
def adjourn(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    view = _person_action(db, jobs, review_id, lambda: reviews.adjourn(db, review_id))
    jobs.start(review_id)
    return view


class LimitInput(BaseModel):
    max_calls: int | None


@router.post("/reviews/{review_id}/call-limit")
def change_call_limit(db: Db, jobs: Jobs, review_id: int, data: LimitInput) -> ReviewView:
    return _person_action(
        db, jobs, review_id, lambda: reviews.raise_call_limit(db, review_id, data.max_calls)
    )


class VoteInput(BaseModel):
    agenda_item_id: int
    vote: Literal["for", "against", "abstain"]
    reason: str = ""


@router.post("/reviews/{review_id}/vote")
def cast_vote(db: Db, jobs: Jobs, review_id: int, data: VoteInput) -> ReviewView:
    def action():
        try:
            reviews.cast_person_vote(db, review_id, data.agenda_item_id, data.vote, data.reason)
        except LookupError:
            raise not_found() from None

    return _person_action(db, jobs, review_id, action)


# --- minutes -----------------------------------------------------------------------------------


def _minutes(db, review_id: int) -> dict:
    try:
        return minutes.get_minutes(db, review_id)
    except LookupError:
        raise not_found("errors.minutes_not_ready") from None


def _minutes_action(db, review_id: int, action) -> dict:
    _minutes(db, review_id)
    try:
        action()
    except minutes.MinutesStateError:
        raise conflict("errors.minutes_approved") from None
    return _minutes(db, review_id)


@router.get("/reviews/{review_id}/minutes")
def get_minutes(db: Db, review_id: int) -> dict:
    return _minutes(db, review_id)


class MinutesTextInput(BaseModel):
    markdown: str


@router.put("/reviews/{review_id}/minutes")
def edit_minutes(db: Db, review_id: int, data: MinutesTextInput) -> dict:
    return _minutes_action(db, review_id, lambda: minutes.edit_draft(db, review_id, data.markdown))


class DecisionInput(BaseModel):
    decision: minutes.Decision
    reason: str = ""


@router.post("/reviews/{review_id}/decision")
def decide(db: Db, review_id: int, data: DecisionInput) -> dict:
    return _minutes_action(
        db, review_id, lambda: minutes.decide(db, review_id, data.decision, data.reason)
    )


@router.post("/reviews/{review_id}/approve")
def approve(db: Db, review_id: int) -> dict:
    return _minutes_action(db, review_id, lambda: minutes.approve(db, review_id))


@router.get("/reviews/{review_id}/minutes.md")
def download_minutes(db: Db, review_id: int) -> PlainTextResponse:
    record = _minutes(db, review_id)
    return PlainTextResponse(
        record["markdown"],
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="acta-{review_id}.md"'},
    )


@router.get("/reviews/{review_id}/log.jsonl")
def download_log(db: Db, review_id: int) -> PlainTextResponse:
    _state(db, review_id)
    return PlainTextResponse(
        export_call_log(db, review_id),
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="registro-{review_id}.jsonl"'},
    )
