"""Convening, running and following a review, and what the person does with it."""

from __future__ import annotations

import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from asamblea.engine import minutes, profiles, questions, reviews, tags
from asamblea.engine.connections import kind_of
from asamblea.engine.export import export_call_log
from asamblea.engine.materials import reads_file
from asamblea.web.deps import ArchiveInput, Db, Jobs, conflict, not_found
from asamblea.web.jobs import ReviewBusy
from asamblea.web.views import ReviewView, load_view

router = APIRouter(prefix="/api")

KEEPALIVE_SECONDS = 15


def _view(db, jobs, review_id: int) -> ReviewView:
    return load_view(db, review_id, jobs.is_running(review_id), jobs.is_stopping(review_id))


def _require(db, review_id: int) -> None:
    """404 if the review does not exist."""
    if db.execute("SELECT 1 FROM review WHERE id = ?", (review_id,)).fetchone() is None:
        raise not_found()


# --- before convening ---------------------------------------------------------------


class SentFile(BaseModel):
    path: str
    size: int


class PreviewInput(BaseModel):
    review_type: reviews.ReviewType
    speaker_ids: list[str]
    rounds: int = Field(reviews.DEFAULT_ROUNDS, ge=1, le=reviews.MAX_ROUNDS)
    deep_reading: bool = True
    # The files that would be sent (ticked and fitting), to estimate tokens and see who reads what.
    files: list[SentFile] = []
    connection_id: int | None = None
    # With it, the estimate comes from what this project's real assemblies spent.
    project_id: int | None = None


class MissingViewpoint(BaseModel):
    slug: str
    label: str


class Preview(BaseModel):
    # With a deep reading first: the calls if its proposal is taken to the assembly.
    estimated_calls: int
    # The calls made before the person decides whether the assembly meets (0: no reading).
    reading_calls: int = 0
    estimated_tokens: int
    # Of those, the deep reading alone (0: no reading).
    reading_tokens: int = 0
    # How many real assemblies of this project the estimate comes from (0: a formula).
    estimate_from_reviews: int = 0
    # The cap a review gets if the person sets none (None: no cap, as in the demo).
    default_max_calls: int | None = None
    missing_viewpoints: list[MissingViewpoint]
    # Speakers who search the internet: what they look up goes to a search engine.
    searching_web: list[str] = []
    # Of those, who also reads material: a file with hidden instructions could try to
    # make them search for what they read.
    reading_and_searching: list[str] = []
    # Nobody reads everything, with code or documents ticked.
    nobody_reads_deep: bool = False
    # The only speaker who reads everything, when there is exactly one: what it misses, nobody sees.
    one_reads_deep: str | None = None
    # Speakers who read some kinds of file, none of which was ticked: they judge from the question.
    nothing_to_read: list[str] = []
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
    calls = reviews.estimate_calls(len(found), data.rounds, data.review_type, data.deep_reading)
    kind = kind_of(db, data.connection_id) or "demo"
    sent = data.files
    reading = {p.id: [f for f in sent if reads_file(p.reads, f.path)] for p in found}
    deep = [p.name for p in found if "all" in p.reads]
    size = sum(f.size for f in sent)
    tokens = reviews.estimate_tokens(
        len(found),
        data.rounds,
        data.review_type,
        size,
        kind,
        read_chars=[sum(f.size for f in reading[p.id]) for p in found],
        searchers=0 if data.deep_reading else sum(p.web for p in found),
        deep_reading=data.deep_reading,
    )
    reading_tokens = reviews.estimate_reading_tokens(size, kind) if data.deep_reading else 0
    from_reviews = 0
    if data.project_id is not None and data.connection_id is not None and found:
        # This project's own real assemblies say more than the formula.
        typical = reviews.typical_spending(db, data.project_id, data.connection_id)
        past = reviews.estimate_from_history(typical, len(found), data.rounds, data.deep_reading)
        if past:
            (reading_tokens, tokens), from_reviews = past, typical["reviews"]
    return Preview(
        estimated_calls=calls,
        reading_calls=reviews.READING_CALLS if data.deep_reading else 0,
        estimated_tokens=tokens,
        reading_tokens=reading_tokens,
        estimate_from_reviews=from_reviews,
        default_max_calls=reviews.default_call_cap(kind, calls),
        missing_viewpoints=[
            MissingViewpoint(slug=s, label=labels.get(s, s))
            for s in reviews.quorum_warnings(data.review_type, found)
        ],
        # Speakers search only in their initial report: after a deep reading there is none.
        searching_web=[p.name for p in found if p.web and not data.deep_reading],
        reading_and_searching=[
            p.name for p in found if p.web and reading[p.id] and not data.deep_reading
        ],
        nobody_reads_deep=bool(found and sent) and not deep,
        one_reads_deep=deep[0] if sent and len(deep) == 1 else None,
        nothing_to_read=[
            p.name
            for p in found
            if sent and p.reads and not reading[p.id] and "structure" not in p.reads
        ],
    )


@router.post("/reviews", status_code=201)
def convene(db: Db, jobs: Jobs, data: reviews.ConveneRequest) -> ReviewView:
    """Convene and start the review straight away."""
    # Reading the folders can be slow: it happens before taking the lock that starts
    # reviews, so nobody else waits for this project's disk.
    prepared = reviews.prepare_convocation(db, data)
    review_id = jobs.create_and_start(lambda: reviews.store_convocation(db, prepared))
    return _view(db, jobs, review_id)


# --- following it -----------------------------------------------------------------------


@router.get("/reviews/{review_id}")
def get_review(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    return _view(db, jobs, review_id)


@router.get("/reviews/{review_id}/events")
async def events(request: Request, db: Db, review_id: int) -> StreamingResponse:
    """Live view (SSE). Each event says what happened; the page then reloads the review."""
    _require(db, review_id)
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
    _require(db, review_id)
    jobs.start(review_id)
    return _view(db, jobs, review_id)


@router.post("/reviews/{review_id}/stop")
def stop(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    """Stop a running review before its next call. Does nothing if it is not running."""
    _require(db, review_id)
    jobs.request_stop(review_id)
    return _view(db, jobs, review_id)


# --- the person, between rounds ------------------------------------------------------------


class FloorInput(BaseModel):
    text: str
    kind: Literal["information", "correction"] = "information"


def _person_action(db, jobs, review_id: int, action) -> ReviewView:
    """What the person does while the review is still: it cannot start in the meantime."""
    _require(db, review_id)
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
    _person_action(db, jobs, review_id, lambda: reviews.continue_review(db, review_id))
    jobs.start(review_id)
    # Built once it runs: the room draws what this says, and must not offer the buttons again.
    return _view(db, jobs, review_id)


@router.post("/reviews/{review_id}/keep-reading")
def keep_reading(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    """Keep the deep reading as the result, without the assembly: no more calls."""
    def keep() -> None:
        try:
            minutes.keep_reading(db, review_id)
        except minutes.MinutesStateError as error:
            raise reviews.ReviewStateError(str(error)) from None

    return _person_action(db, jobs, review_id, keep)


@router.post("/reviews/{review_id}/adjourn")
def adjourn(db: Db, jobs: Jobs, review_id: int) -> ReviewView:
    _person_action(db, jobs, review_id, lambda: reviews.adjourn(db, review_id))
    jobs.start(review_id)
    return _view(db, jobs, review_id)


# --- archiving and deleting -------------------------------------------------------------------


@router.post("/reviews/{review_id}/archive")
def archive_review(db: Db, jobs: Jobs, review_id: int, data: ArchiveInput) -> ReviewView:
    """Hide it from the project's list, or bring it back. Possible at any moment."""
    _require(db, review_id)
    reviews.archive_review(db, review_id, data.archived)
    return _view(db, jobs, review_id)


@router.delete("/reviews/{review_id}", status_code=204, response_class=Response)
def delete_review(db: Db, jobs: Jobs, review_id: int) -> None:
    """Delete a review that has no approved minutes. Never while it runs."""
    _require(db, review_id)
    try:
        # Nor while a question about it is being answered: that call would be paid for
        # and its answer written on rows that are gone.
        with jobs.idle(review_id, no_questions=True):
            reviews.delete_review(db, review_id)
    except ReviewBusy:
        raise conflict("errors.review_running") from None
    except reviews.ReviewStateError:
        raise conflict("errors.approved_stays") from None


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
        reviews.cast_person_vote(db, review_id, data.agenda_item_id, data.vote, data.reason)

    return _person_action(db, jobs, review_id, action)


# --- minutes -----------------------------------------------------------------------------------


def _minutes(db, review_id: int) -> dict:
    return minutes.get_minutes(db, review_id)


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
    _require(db, review_id)
    return PlainTextResponse(
        export_call_log(db, review_id),
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="registro-{review_id}.jsonl"'},
    )


# --- ruegos y preguntas ------------------------------------------------------------------


class QuestionInput(BaseModel):
    target: str  # a speaker's profile id, "all" or "secretary"
    text: str


@router.get("/reviews/{review_id}/questions")
def list_questions(db: Db, review_id: int) -> list[questions.Question]:
    _require(db, review_id)
    return questions.list_questions(db, review_id)


@router.post("/reviews/{review_id}/questions", status_code=202)
def ask_question(db: Db, jobs: Jobs, review_id: int, data: QuestionInput) -> list[questions.Question]:
    """Store the question and answer it in the background: a real model can take a while."""
    _require(db, review_id)
    question_id = questions.add_question(db, review_id, data.target, data.text)
    jobs.ask(question_id, review_id)
    return questions.list_questions(db, review_id)
