"""Ruegos y preguntas: questions to a participant, to everyone or to the secretary.

They come after the debate, and never change it: the answers are kept apart from the
statements and the minutes. Each question is a single call, also when it goes to every
speaker (they answer side by side in one go, so asking everyone does not multiply the
spending). The calls are logged and counted in the review's spending; they do not count
towards the debate's call cap, but a review takes at most MAX_QUESTIONS of them.
"""

from __future__ import annotations

import sqlite3
from typing import Literal

from pydantic import BaseModel

from asamblea.engine.connections.base import (
    CompletionRequest,
    CompletionResult,
    Provider,
    ProviderError,
)
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound, UserError
from asamblea.engine.profiles import Profile
from asamblea.engine.prompts import (
    _debate,
    _proposals,
    _role,
    _summons,
    secretary_system,
    speaker_system,
)
from asamblea.engine.schemas import ModelOutputError, _Answer, parse_answer
from asamblea.engine.state import ReviewState, load_review

MAX_QUESTIONS = 20
MAX_QUESTION_CHARS = 2_000
# Questions are asked once the debate is over: before, the speakers are still talking.
ASKABLE_STATUSES = ("minutes_draft", "approved")

ALL = "all"
SECRETARY = "secretary"


class QuestionError(UserError):
    area = "question"


class Answer(BaseModel):
    profile_id: str | None  # None: the secretary
    text: str


class Question(BaseModel):
    id: int
    review_id: int
    target: str
    text: str
    status: Literal["pending", "answered", "failed"]
    error: str
    answers: list[Answer]
    created_at: str


# --- what the model answers ---------------------------------------------------------------


class _One(_Answer):
    answer: str


class _SpeakerAnswer(_Answer):
    speaker_id: str
    answer: str


class _Everyone(_Answer):
    answers: list[_SpeakerAnswer]


# --- storing -----------------------------------------------------------------------------


def list_questions(conn: sqlite3.Connection, review_id: int) -> list[Question]:
    rows = conn.execute(
        "SELECT * FROM review_question WHERE review_id = ? ORDER BY id", (review_id,)
    ).fetchall()
    answers: dict[int, list[Answer]] = {}
    for a in conn.execute(
        "SELECT a.question_id, a.profile_id, a.text FROM review_answer a"
        " JOIN review_question q ON q.id = a.question_id WHERE q.review_id = ? ORDER BY a.id",
        (review_id,),
    ):
        answers.setdefault(a[0], []).append(Answer(profile_id=a[1], text=a[2]))
    return [
        Question(
            id=r["id"],
            review_id=r["review_id"],
            target=r["target"],
            text=r["text"],
            status=r["status"],
            error=r["error"],
            answers=answers.get(r["id"], []),
            created_at=r["created_at"],
        )
        for r in rows
    ]


def add_question(conn: sqlite3.Connection, review_id: int, target: str, text: str) -> int:
    """Store a question to answer. Checks it can be asked; does not call the model."""
    text = text.strip()
    if not text:
        raise QuestionError("empty")
    if len(text) > MAX_QUESTION_CHARS:
        raise QuestionError("too_long", str(MAX_QUESTION_CHARS))
    state = load_review(conn, review_id)
    if state.status not in ASKABLE_STATUSES:
        raise QuestionError("not_yet")
    if target not in (ALL, SECRETARY) and state.speaker(target) is None:
        raise QuestionError("unknown_target", target)
    asked = conn.execute("SELECT COUNT(*) FROM review_question WHERE review_id = ?", (review_id,)).fetchone()[
        0
    ]
    if asked >= MAX_QUESTIONS:
        raise QuestionError("too_many", str(MAX_QUESTIONS))
    with transaction(conn):
        return conn.execute(
            "INSERT INTO review_question (review_id, target, text, created_at) VALUES (?, ?, ?, ?)",
            (review_id, target, text, utc_now()),
        ).lastrowid


def _earlier(conn: sqlite3.Connection, review_id: int, before: int) -> str:
    """Earlier questions and answers, so a follow-up question makes sense."""
    lines = []
    for q in list_questions(conn, review_id):
        if q.id >= before or q.status != "answered":
            continue
        lines.append(f"The person asked ({q.target}): {q.text}")
        lines += [f"  {a.profile_id or 'secretary'}: {a.text}" for a in q.answers]
    return "Earlier questions after the debate:\n" + "\n".join(lines) if lines else ""


def _minutes_text(conn: sqlite3.Connection, review_id: int) -> str:
    row = conn.execute("SELECT markdown FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    return f"The minutes:\n{row[0]}" if row else ""


def build_request(conn: sqlite3.Connection, question_id: int) -> tuple[ReviewState, CompletionRequest, str]:
    """The call for a stored question, and its target."""
    row = conn.execute("SELECT * FROM review_question WHERE id = ?", (question_id,)).fetchone()
    if row is None:
        raise NotFound(question_id)
    state = load_review(conn, row["review_id"])
    target, text = row["target"], row["text"]
    # What everyone asked knows: the summons, the proposals, the debate and earlier questions.
    shared = "\n\n".join(
        part
        for part in (
            _summons(state),
            _proposals(state),
            _debate(state),
            _earlier(conn, state.id, question_id),
        )
        if part
    )
    if target == SECRETARY:
        request = _to_secretary(conn, state, shared, text)
    elif target == ALL:
        request = _to_everyone(state, shared, text)
    else:
        request = _to_speaker(state, state.speaker(target), shared, text)
    return state, request, target


def _to_secretary(conn: sqlite3.Connection, state: ReviewState, shared: str, text: str) -> CompletionRequest:
    prompt = f"""{shared}

{_minutes_text(conn, state.id)}

The debate is over. The person asks you, the secretary, a question about it. Answer from \
what was said, without giving your own opinion; name who said what. If the debate does not \
say it, answer that it does not.
Question: {text}
Answer with {{"answer": "..."}}."""
    return CompletionRequest(
        task="question_secretary",
        system=secretary_system(state),
        prompt=prompt,
        read_files=False,
        review=state,
    )


def _to_everyone(state: ReviewState, shared: str, text: str) -> CompletionRequest:
    """One call for every speaker: their answers side by side."""
    roles = "\n\n".join(f"{p.id}:\n{_role(p)}" for p in state.speakers)
    prompt = f"""{shared}

The debate is over. The person asks every speaker the same question. Answer once for each \
speaker below, each in their own role and consistent with what they said in the debate; if \
one changed position, they say so. Keep each answer to a few sentences.

The speakers:
{roles}

Question: {text}
Answer with {{"answers": [{{"speaker_id": "...", "answer": "..."}}]}}, one entry per speaker."""
    return CompletionRequest(
        task="question_all", system=speaker_system(state), prompt=prompt, read_files=False, review=state
    )


def _to_speaker(state: ReviewState, profile: Profile, shared: str, text: str) -> CompletionRequest:
    prompt = f"""{shared}

The debate is over. The person asks you a question. Answer in your role, consistent with \
what you said in the debate; if you changed position, say so. A few sentences.
Question: {text}
Answer with {{"answer": "..."}}.

{_role(profile)}"""
    return CompletionRequest(
        task="question_speaker",
        system=speaker_system(state),
        prompt=prompt,
        speaker_id=profile.id,
        model=profile.model,
        read_files=False,
        review=state,
    )


def answer_question(conn: sqlite3.Connection, provider: Provider, question_id: int) -> Question:
    """Call the model for a stored question and keep the answer, or why it failed."""
    state, request, target = build_request(conn, question_id)
    try:
        result = provider.complete(request)
    except ProviderError as error:
        # As in the debate: a call that failed may still have been spent, so it is on record.
        _log_call(conn, state, request, CompletionResult(text=f"[error] {error}", model=request.model or ""))
        _fail(conn, question_id, str(error))
        raise
    _log_call(conn, state, request, result)
    try:
        answers = _read(state, target, result.text)
    except ModelOutputError as error:
        _fail(conn, question_id, f"The answer could not be read: {error}")
        raise
    with transaction(conn):
        conn.executemany(
            "INSERT INTO review_answer (question_id, profile_id, text) VALUES (?, ?, ?)",
            [(question_id, a.profile_id, a.text) for a in answers],
        )
        conn.execute(
            "UPDATE review_question SET status = 'answered', error = '' WHERE id = ?", (question_id,)
        )
    return next(q for q in list_questions(conn, state.id) if q.id == question_id)


def _log_call(
    conn: sqlite3.Connection, state: ReviewState, request: CompletionRequest, result: CompletionResult
) -> None:
    """Questions are not counted towards the review's cap, but what they spend is kept."""
    with transaction(conn):
        conn.execute(
            "INSERT INTO call_log (review_id, task, profile_id, round, system, prompt, response, model,"
            " is_demo, input_tokens, cache_read_tokens, output_tokens, cost, created_at)"
            " VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                state.id,
                request.task,
                request.speaker_id,
                request.system,
                request.prompt,
                result.text,
                result.model,
                int(result.is_demo),
                result.input_tokens,
                result.cache_read_tokens,
                result.output_tokens,
                result.cost,
                utc_now(),
            ),
        )


def _read(state: ReviewState, target: str, text: str) -> list[Answer]:
    if target == SECRETARY:
        return [Answer(profile_id=None, text=parse_answer(text, _One).answer.strip())]
    if target != ALL:
        return [Answer(profile_id=target, text=parse_answer(text, _One).answer.strip())]
    # Only real speakers, each once, in the order they sit.
    said = {a.speaker_id: a.answer.strip() for a in parse_answer(text, _Everyone).answers}
    answers = [Answer(profile_id=p.id, text=said[p.id]) for p in state.speakers if said.get(p.id)]
    if not answers:
        raise ModelOutputError("No speaker answered")
    return answers


def mark_abandoned_questions(conn: sqlite3.Connection) -> None:
    """On opening the app: a question still waiting was cut off when it closed."""
    with transaction(conn):
        conn.execute(
            "UPDATE review_question SET status = 'failed', error = 'The app closed before the answer came'"
            " WHERE status = 'pending'"
        )


def _fail(conn: sqlite3.Connection, question_id: int, error: str) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE review_question SET status = 'failed', error = ? WHERE id = ?", (error[:500], question_id)
        )
