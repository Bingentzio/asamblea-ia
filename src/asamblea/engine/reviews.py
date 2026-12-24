"""Convening a review, and what the person can do while it runs.

Convening fixes the question, type, agenda, speakers and the context that will
be sent. After that the runner (``runner.py``) takes over.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from importlib import resources
from pathlib import Path
from statistics import median
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from asamblea.engine import library
from asamblea.engine.connections import get_connection, reads_files
from asamblea.engine.context import (
    MAX_CONTEXT_BUDGET,
    MAX_CONTEXT_CHARS,
    MAX_ON_REQUEST_CHARS,
    MIN_CONTEXT_BUDGET,
    ContextSelection,
    SourceFile,
    fit_to_budget,
    git_commit,
    scan_folders,
)
from asamblea.engine.db import forget_deleted, transaction, utc_now
from asamblea.engine.errors import NotFound, UserError
from asamblea.engine.minutes import refresh_markdown
from asamblea.engine.profiles import Profile, ProfileNotFound, get_profile
from asamblea.engine.prompts import FRAGMENTS_BUDGET
from asamblea.engine.workspaces import get_project

# code_review is "review and propose changes": what is there, code or documents, and what
# to change in it. It was two kinds of review until they turned out to run the same debate.
ReviewType = Literal["validate_decision", "code_review", "assess_idea", "explore_options"]

MAX_AGENDA_ITEMS = 3
MIN_SPEAKERS = 2
MAX_SPEAKERS = 8  # Each speaker reads the others: the text read grows with the square.
RECOMMENDED_SPEAKERS = (4, 6)
DEFAULT_ROUNDS = 2
MAX_ROUNDS = 4


class ConveneError(UserError):
    """The review cannot be convened. ``code`` names the rule that failed."""
    area = "convene"


class ProjectNotFound(NotFound):
    """Convening in a project that does not exist (it was removed, for example)."""


class ReviewStateError(RuntimeError):
    """The action does not fit the current state of the review."""


class AgendaItemInput(BaseModel):
    title: str = Field(min_length=1)
    # For "validate a decision" this is the decision itself, and becomes the proposal.
    description: str = ""


class ConveneRequest(BaseModel):
    project_id: int
    question: str = Field(min_length=1)
    review_type: ReviewType
    agenda: list[AgendaItemInput]
    speaker_ids: list[str]
    connection_id: int
    rounds: int = DEFAULT_ROUNDS
    pause_between_rounds: bool = True
    # Go to the last round as soon as nothing is left to debate.
    close_early: bool = True
    # Start with a deep reading (one call) and stop there, so the person decides whether
    # to take its proposal to the assembly.
    deep_reading: bool = True
    # Go on to the assembly without asking: for scripts and tests.
    assembly_after_reading: bool = False
    max_calls: int | None = None
    # Files the person ticked before launching; None sends every file (as many as fit).
    included_paths: list[str] | None = None
    # Characters sent whole in each initial report (an advanced option).
    context_budget: int = Field(MAX_CONTEXT_CHARS, ge=MIN_CONTEXT_BUDGET, le=MAX_CONTEXT_BUDGET)
    # Hours of work available for what is decided: the app says when the plan goes over.
    hours_available: float | None = Field(None, gt=0, le=100_000)
    language: str = "es"
    # Library documents the person unticked before launching.
    excluded_documents: list[int] = []


# --- before convening: what will be sent, how much it costs, who is missing ------


def context_files(
    conn: sqlite3.Connection,
    project_id: int,
    withheld: list[str] | None = None,
    unread: list[str] | None = None,
) -> list[SourceFile]:
    """Files that would be sent for this project, so the person can untick some.
    ``withheld`` receives those never sent because they hold secrets, and ``unread``
    those that cannot be read (too big, not UTF-8)."""
    project = get_project(conn, project_id)
    if not project.folders:
        return []
    return scan_folders(project.folders, project.ignore_patterns, withheld, unread)


def context_preview(
    conn: sqlite3.Connection,
    project_id: int,
    included_paths: Iterable[str] | None = None,
    budget: int = MAX_CONTEXT_CHARS,
    can_open_files: bool = False,
) -> ContextSelection:
    """What will be sent and what does not fit, of the files ticked (all, with None).

    Only the ticked paths travel: in a large repository the person may tick a few
    out of thousands. If the connection can open files, what does not fit whole
    is kept for speakers to open instead of being left out.
    """
    files = context_files(conn, project_id)
    if included_paths is not None:
        wanted = set(included_paths)
        files = [f for f in files if f.path in wanted]
    return fit_to_budget(files, budget, MAX_ON_REQUEST_CHARS if can_open_files else 0)


def needs_proposal_call(review_type: str) -> bool:
    """When validating a decision, the decision itself is the proposal: the secretary's
    call after the reports only lists the findings."""
    return review_type != "validate_decision"


READING_CALLS = 1


def estimate_calls(
    speakers: int, rounds: int, review_type: str = "code_review", deep_reading: bool = False
) -> int:
    """Reports + findings and proposal + one statement per speaker and round + minutes.

    With 5 speakers and 2 rounds: 5 + 1 + 10 + 1 = 17. It is the most: rounds with nothing
    left to debate are skipped. With a deep reading first, that single call replaces the
    reports and the secretary's: 1 + 10 + 1 = 12, and only 1 if the person stops there.
    """
    before = READING_CALLS if deep_reading else speakers + 1
    return before + speakers * rounds + 1


# Rough sizes, in tokens, to estimate a review before convening it. Measured on
# a real review with Claude Code (December 2026); they are an order of size.
CHARS_PER_TOKEN = 4
_INSTRUCTIONS = 1_200   # system prompt, convocation, role and what is asked
_STATEMENT = 400        # one statement, as the others read it in the debate
_ANSWER = 3_500         # what the model writes in each call, its reasoning included
_FRAGMENTS = FRAGMENTS_BUDGET // CHARS_PER_TOKEN  # most cited fragments a round sends
# What a speaker who searches the internet reads in results and pages (case 2: about 35 000).
_SEARCH = 30_000
# What a connection adds to every call by itself (Claude Code: its tools and rules).
PROVIDER_OVERHEAD = {"claude_code": 3_500}
# Calls allowed above the estimate before a review stops by itself. An answer
# that cannot be used still counts as a call.
CALL_CAP_MARGIN = 3


def estimate_tokens(
    speakers: int,
    rounds: int,
    review_type: str,
    context_chars: int,
    connection_kind: str = "demo",
    read_chars: list[int] | None = None,
    searchers: int = 0,
    deep_reading: bool = False,
) -> int:
    """Approximate tokens of a whole review, read and written.

    With a deep reading first there are no reports: the reading reads everything once
    (``estimate_reading_tokens``) and the rounds and the minutes follow.

    ``read_chars`` says how much of the material each speaker reads (by default,
    all of it): it goes whole in their initial report, and each round sends them
    the debate so far and at most ``_FRAGMENTS`` of cited fragments. Each speaker
    who searches the internet reads about ``_SEARCH`` more in its report.
    """
    reads = read_chars if read_chars is not None else [context_chars] * speakers
    code = [chars // CHARS_PER_TOKEN for chars in reads]
    per_call = _ANSWER + PROVIDER_OVERHEAD.get(connection_kind, 0)
    if deep_reading:
        total = estimate_reading_tokens(context_chars, connection_kind) - per_call
    else:
        total = speakers * _INSTRUCTIONS + sum(code) + searchers * _SEARCH
        total += _INSTRUCTIONS + speakers * _STATEMENT  # the secretary: findings and proposal
    fragments = sum(min(c, _FRAGMENTS) for c in code) / speakers if speakers else 0
    for spoken in range(speakers, speakers * (rounds + 1)):
        total += _INSTRUCTIONS + round(fragments) + spoken * _STATEMENT
    total += _INSTRUCTIONS + speakers * (rounds + 1) * _STATEMENT
    return total + estimate_calls(speakers, rounds, review_type, deep_reading) * per_call


def estimate_reading_tokens(context_chars: int, connection_kind: str = "demo") -> int:
    """Approximate tokens of the deep reading alone: everything sent, once, and its answer."""
    per_call = _ANSWER + PROVIDER_OVERHEAD.get(connection_kind, 0)
    return _INSTRUCTIONS + context_chars // CHARS_PER_TOKEN + per_call


def typical_spending(conn: sqlite3.Connection, project_id: int, connection_id: int) -> dict:
    """What a call of each task really spent in this project with this connection: the
    median of tokens read (without the cache) and written, and how many assemblies it
    comes from. The project's own past says more than any formula: same material, same
    connection. Demo calls never count."""
    rows = conn.execute(
        "SELECT c.task, c.review_id,"
        " c.input_tokens - c.cache_read_tokens + c.output_tokens AS tokens"
        " FROM call_log c JOIN review r ON r.id = c.review_id"
        " WHERE r.project_id = ? AND r.connection_id = ? AND c.is_demo = 0"
        " AND c.response NOT LIKE '[error]%'",
        (project_id, connection_id),
    ).fetchall()
    by_task: dict[str, list[int]] = {}
    for row in rows:
        by_task.setdefault(row["task"], []).append(row["tokens"])
    return {
        "per_call": {task: round(median(spent)) for task, spent in by_task.items()},
        "reviews": len({row["review_id"] for row in rows}),
    }


def estimate_from_history(
    typical: dict, speakers: int, rounds: int, deep_reading: bool
) -> tuple[int, int] | None:
    """(tokens of the reading, tokens of the whole review) from what past calls spent, or
    None when the project has no real call of some task the review would make."""
    spent = typical["per_call"]
    before = ["deep_reading"] if deep_reading else ["initial_report", "proposal"]
    if any(task not in spent for task in [*before, "statement", "minutes"]):
        return None
    if deep_reading:
        first = spent["deep_reading"]
    else:
        first = speakers * spent["initial_report"] + spent["proposal"]
    total = first + speakers * rounds * spent["statement"] + spent["minutes"]
    return (first if deep_reading else 0), total


def default_call_cap(connection_kind: str, estimated_calls: int) -> int | None:
    """Without a cap of their own, real connections stop a little above the estimate."""
    if connection_kind == "demo":
        return None
    return estimated_calls + CALL_CAP_MARGIN


@cache
def _quorum() -> dict[str, list[str]]:
    return yaml.safe_load(
        (resources.files("asamblea.catalog") / "quorum.yaml").read_text(encoding="utf-8")
    )


def quorum_warnings(review_type: str, speakers: Iterable[Profile]) -> list[str]:
    """Tags of important viewpoints that no speaker has. Computed without AI; never blocks."""
    expected = _quorum().get(review_type, [])
    present = {tag for profile in speakers for tag in profile.tags}
    return [tag for tag in expected if tag not in present]


# --- convening ---------------------------------------------------------------------


def _validate(request: ConveneRequest) -> None:
    if not 1 <= len(request.agenda) <= MAX_AGENDA_ITEMS:
        raise ConveneError("agenda_size", f"1 to {MAX_AGENDA_ITEMS} items")
    if len(set(request.speaker_ids)) != len(request.speaker_ids):
        raise ConveneError("duplicate_speaker")
    if not MIN_SPEAKERS <= len(request.speaker_ids) <= MAX_SPEAKERS:
        raise ConveneError("speaker_count", f"{MIN_SPEAKERS} to {MAX_SPEAKERS} speakers")
    if not 1 <= request.rounds <= MAX_ROUNDS:
        raise ConveneError("round_count", f"1 to {MAX_ROUNDS} rounds")
    if request.review_type == "validate_decision" and not all(
        item.description.strip() for item in request.agenda
    ):
        raise ConveneError("decision_missing", "each item needs the decision to validate")
    if request.max_calls is not None and request.max_calls < 1:
        raise ConveneError("call_limit")


def convene(conn: sqlite3.Connection, request: ConveneRequest) -> int:
    """Create the review and freeze its context. Returns the review id."""
    return store_convocation(conn, prepare_convocation(conn, request))


@dataclass(frozen=True)
class Convocation:
    """A convocation checked and with its material read, ready to be stored."""

    request: ConveneRequest
    project_id: int
    speakers: list
    context: object
    commits: dict[str, str]
    max_calls: int | None
    fragments: list


def prepare_convocation(conn: sqlite3.Connection, request: ConveneRequest) -> Convocation:
    """The slow half of convening: check the request and read the folders and the
    libraries. It writes nothing about the review, so it needs no lock: other reviews
    start and end meanwhile, however slow the disk."""
    project, connection, speakers = _who_and_where(conn, request)
    try:
        # Only what is sent is stored: prompts and citation checks use exactly this.
        context = context_preview(
            conn, project.id, request.included_paths, request.context_budget, reads_files(connection.kind)
        )
    except NotADirectoryError as error:
        raise ConveneError("folder_missing", str(error)) from None
    commits = {
        folder: commit for folder in project.folders if (commit := git_commit(Path(folder)))
    }
    max_calls = request.max_calls or default_call_cap(
        connection.kind,
        estimate_calls(len(speakers), request.rounds, request.review_type, request.deep_reading),
    )
    fragments = _library_fragments(conn, project.id, request, speakers)
    return Convocation(request, project.id, speakers, context, commits, max_calls, fragments)


def store_convocation(conn: sqlite3.Connection, prepared: Convocation) -> int:
    """The quick half: create the review with what was read. Returns the review id."""
    request, context, commits = prepared.request, prepared.context, prepared.commits
    speakers, fragments, max_calls = prepared.speakers, prepared.fragments, prepared.max_calls
    now = utc_now()
    with transaction(conn):
        # The project may have been deleted while its folders were being read.
        project = conn.execute("SELECT id FROM project WHERE id = ?", (prepared.project_id,)).fetchone()
        if project is None:
            raise ProjectNotFound(prepared.project_id)
        review_id = conn.execute(
            "INSERT INTO review (project_id, question, review_type, connection_id, language,"
            " rounds_planned, pause_between_rounds, close_early, max_calls, code_commits,"
            " context_left_out, created_at, updated_at, deep_reading, rounds_allowed,"
            " hours_available)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                prepared.project_id,
                request.question,
                request.review_type,
                request.connection_id,
                request.language,
                request.rounds,
                int(request.pause_between_rounds),
                int(request.close_early),
                max_calls,
                json.dumps(commits),
                json.dumps(context.left_out),
                now,
                now,
                int(request.deep_reading),
                # After the reading the person decides: no round is allowed until then.
                0 if request.deep_reading and not request.assembly_after_reading else 1,
                request.hours_available,
            ),
        ).lastrowid
        # The project remembers the connection it last convened with.
        conn.execute(
            "UPDATE project SET default_connection_id = ? WHERE id = ?",
            (request.connection_id, prepared.project_id),
        )
        _store_agenda_and_speakers(conn, review_id, request, speakers)
        _store_files(conn, review_id, context, fragments)
    return review_id


def _who_and_where(conn: sqlite3.Connection, request: ConveneRequest):
    """The project, the connection and the speakers of a convocation, checked."""
    _validate(request)
    try:
        project = get_project(conn, request.project_id)
    except LookupError:
        raise ProjectNotFound(request.project_id) from None
    try:
        connection = get_connection(conn, request.connection_id)
    except LookupError:
        raise ConveneError("connection_missing") from None
    if connection.workspace_id != project.workspace_id:
        raise ConveneError("connection_missing", "the connection belongs to another workspace")
    try:
        speakers = [get_profile(conn, pid) for pid in request.speaker_ids]
    except ProfileNotFound as error:
        raise ConveneError("profile_missing", str(error)) from None
    return project, connection, speakers


def _store_agenda_and_speakers(conn, review_id: int, request: ConveneRequest, speakers) -> None:
    conn.executemany(
        "INSERT INTO agenda_item (review_id, position, title, description) VALUES (?, ?, ?, ?)",
        [(review_id, n, i.title, i.description) for n, i in enumerate(request.agenda, start=1)],
    )
    # Each speaker as they were that day: later changes to the profile do not touch the minutes.
    conn.executemany(
        "INSERT INTO review_speaker (review_id, profile_id, position, profile_snapshot)"
        " VALUES (?, ?, ?, ?)",
        [(review_id, p.id, n, p.model_dump_json()) for n, p in enumerate(speakers, start=1)],
    )


def _store_files(conn, review_id: int, context, fragments) -> None:
    """What is sent: the project's files, whole or on request, and the library fragments."""
    conn.executemany(
        "INSERT INTO review_file (review_id, path, content, sha256, sent_whole)"
        " VALUES (?, ?, ?, ?, ?)",
        [(review_id, f.path, f.content, f.sha256, 1) for f in context.included]
        + [(review_id, f.path, f.content, f.sha256, 0) for f in context.on_request],
    )
    # Library fragments are kept as they were sent: what the document said that day.
    conn.executemany(
        "INSERT INTO review_file (review_id, path, content, sha256, sent_whole, fragments)"
        " VALUES (?, ?, ?, ?, 1, ?)",
        [
            (review_id, path, content, hashlib.sha256(content.encode()).hexdigest(), json.dumps(ranges))
            for path, content, ranges in library.as_review_files(
                fragments, taken=[f.path for f in (*context.included, *context.on_request)]
            )
        ],
    )


LIBRARY_FOLDER = "bibliotecas"
# Characters of library fragments sent to a review, all speakers together.
LIBRARY_BUDGET = 30_000


def _library_fragments(
    conn: sqlite3.Connection, project_id: int, request: ConveneRequest, speakers: list[Profile]
) -> list[library.Fragment]:
    """The library fragments that match what is debated, for those who read documents.

    Folders are checked first, so nothing stale is sent. The search uses the question,
    the agenda and what the speakers who read documents look for; without AI.
    """
    readers = [p for p in speakers if "all" in p.reads or "docs" in p.reads]
    if not readers or not library.project_libraries(conn, project_id):
        return []
    library.sync_project(conn, project_id)
    looked_for = [request.question]
    looked_for += [f"{i.title} {i.description}" for i in request.agenda]
    looked_for += [f"{p.concerns} {' '.join(p.review_focus)}" for p in readers]
    found = library.search(
        conn, project_id, "\n".join(looked_for), LIBRARY_BUDGET, excluded=request.excluded_documents
    )
    return [
        library.Fragment(**{**f.__dict__, "path": f"{LIBRARY_FOLDER}/{f.path}"}) for f in found
    ]


# --- what the person does while the review runs --------------------------------------


def _status(conn: sqlite3.Connection, review_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT status, rounds_allowed, rounds_planned, deep_reading FROM review WHERE id = ?",
        (review_id,),
    ).fetchone()
    if row is None:
        raise NotFound(review_id)
    return row


def ask_for_the_floor(
    conn: sqlite3.Connection,
    review_id: int,
    text: str,
    kind: Literal["information", "correction"] = "information",
) -> None:
    """Add information or a correction between rounds. Speakers read it next round."""
    with transaction(conn):
        row = _status(conn, review_id)
        if row["status"] != "awaiting_person":
            raise ReviewStateError("The floor can only be asked for between rounds")
        conn.execute(
            "INSERT INTO person_note (review_id, after_round, kind, text, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (review_id, row["rounds_allowed"], kind, text, utc_now()),
        )


def continue_review(conn: sqlite3.Connection, review_id: int) -> None:
    """Let the next round start."""
    with transaction(conn):
        row = _status(conn, review_id)
        if row["status"] != "awaiting_person":
            raise ReviewStateError("The review is not waiting for the person")
        conn.execute(
            "UPDATE review SET status = 'running', rounds_allowed = rounds_allowed + 1,"
            " updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )


def adjourn(conn: sqlite3.Connection, review_id: int) -> None:
    """End the debate early: one closing round, in which the speakers vote, then the minutes.

    Speakers vote in their last statement, so the round after the last one started
    becomes the final one. A round cut off halfway is finished first: those who
    already spoke in it were not asked to vote.
    """
    with transaction(conn):
        row = _status(conn, review_id)
        if row["status"] in ("minutes_draft", "approved"):
            raise ReviewStateError("The debate is already over")
        if row["deep_reading"] and row["rounds_allowed"] == 0:
            # Adjourning would run the whole assembly without the person having chosen it.
            raise ReviewStateError("The person has not taken the reading to the assembly yet")
        started = conn.execute(
            "SELECT COALESCE(MAX(round), 0) FROM statement WHERE review_id = ?", (review_id,)
        ).fetchone()[0]
        closing = min(row["rounds_planned"], started + 1)
        conn.execute(
            "UPDATE review SET adjourned = 1, rounds_planned = ?, rounds_allowed = ?,"
            " status = CASE WHEN status = 'awaiting_person' THEN 'running' ELSE status END,"
            " updated_at = ? WHERE id = ?",
            (closing, closing, utc_now(), review_id),
        )


def cast_person_vote(
    conn: sqlite3.Connection,
    review_id: int,
    agenda_item_id: int,
    vote: Literal["for", "against", "abstain"],
    reason: str = "",
) -> None:
    """The person's own vote. It is shown apart and never added to the others."""
    owner = conn.execute(
        "SELECT review_id FROM agenda_item WHERE id = ?", (agenda_item_id,)
    ).fetchone()
    if owner is None or owner["review_id"] != review_id:
        raise NotFound(agenda_item_id)
    with transaction(conn):
        # Checked inside the transaction, so an approval at the same moment cannot slip in.
        if _status(conn, review_id)["status"] == "approved":
            raise ReviewStateError("The minutes are approved")
        conn.execute(
            "INSERT INTO vote (agenda_item_id, voter_kind, voter_id, vote, reason, created_at)"
            " VALUES (?, 'person', 'person', ?, ?, ?)"
            " ON CONFLICT (agenda_item_id, voter_kind, voter_id)"
            " DO UPDATE SET vote = excluded.vote, reason = excluded.reason",
            (agenda_item_id, vote, reason, utc_now()),
        )
        refresh_markdown(conn, review_id)


def raise_call_limit(conn: sqlite3.Connection, review_id: int, max_calls: int | None) -> None:
    """Change the call cap, for example to resume a review stopped by it.

    Only while the review is unfinished, never below one call, and without a cap only
    with the demo: a subscription is not paid per call, so its cap is the only brake.
    Asked for no cap, a real connection gets instead the calls the review still needs,
    plus the usual margin: the person can go on from the screen, and the brake stays.
    """
    if max_calls is not None and max_calls < 1:
        raise ConveneError("call_limit", "at least 1 call")
    with transaction(conn):
        row = conn.execute(
            "SELECT r.status, c.kind FROM review r LEFT JOIN connection c ON c.id = r.connection_id"
            " WHERE r.id = ?",
            (review_id,),
        ).fetchone()
        if row is None:
            raise NotFound(review_id)
        if row["status"] in ("minutes_draft", "approved"):
            raise ReviewStateError("The review is finished: its call cap no longer changes")
        if max_calls is None and row["kind"] != "demo":
            max_calls = _cap_to_finish(conn, review_id)
        conn.execute(
            "UPDATE review SET max_calls = ?, updated_at = ? WHERE id = ?",
            (max_calls, utc_now(), review_id),
        )


def _cap_to_finish(conn: sqlite3.Connection, review_id: int) -> int:
    """The calls already made plus those the review can still need, and the margin."""
    row = conn.execute(
        "SELECT calls_made, rounds_planned, review_type, deep_reading,"
        " (SELECT COUNT(*) FROM review_speaker s WHERE s.review_id = review.id) AS speakers"
        " FROM review WHERE id = ?",
        (review_id,),
    ).fetchone()
    whole = estimate_calls(
        row["speakers"], row["rounds_planned"], row["review_type"], bool(row["deep_reading"])
    )
    # Past the estimate (retries, a closing round): one more round and the minutes.
    left = max(whole - row["calls_made"], row["speakers"] + 1)
    return row["calls_made"] + left + CALL_CAP_MARGIN


# --- reviews that stopped without saying so ---------------------------------------------

SERVER_STOPPED = "server_stopped"


def mark_interrupted(conn: sqlite3.Connection, review_ids: Iterable[int], reason: str) -> None:
    """Mark reviews as interrupted if they still say they are running. Resuming them
    never repeats finished work."""
    with transaction(conn):
        conn.executemany(
            "UPDATE review SET status = 'interrupted', stop_reason = ?, updated_at = ?"
            " WHERE id = ? AND status IN ('convened', 'running')",
            [(reason, utc_now(), review_id) for review_id in review_ids],
        )


def mark_abandoned(conn: sqlite3.Connection) -> list[int]:
    """Reviews left running when the app closed. Call it once at startup, before anything runs."""
    ids = [
        r["id"] for r in conn.execute("SELECT id FROM review WHERE status IN ('convened', 'running')")
    ]
    mark_interrupted(conn, ids, SERVER_STOPPED)
    return ids


# --- listing ---------------------------------------------------------------------------------


class ReviewSummary(BaseModel):
    id: int
    question: str
    review_type: str
    status: str
    decision: str | None
    created_at: str
    archived: bool = False


def list_reviews(conn: sqlite3.Connection, project_id: int) -> list[ReviewSummary]:
    """The project's reviews, newest first, with the decision of their minutes.

    Archived ones are included and say so; the interface lists them apart.
    """
    rows = conn.execute(
        "SELECT r.id, r.question, r.review_type, r.status, r.created_at, m.decision,"
        " r.archived_at IS NOT NULL AS archived"
        " FROM review r LEFT JOIN minutes m ON m.review_id = r.id"
        " WHERE r.project_id = ? ORDER BY r.id DESC",
        (project_id,),
    )
    return [ReviewSummary(**dict(row)) for row in rows]


# --- archiving and deleting -------------------------------------------------------------------


def archive_review(conn: sqlite3.Connection, review_id: int, archived: bool = True) -> None:
    """Hide the review from the project's list, or bring it back. Nothing is deleted."""
    _status(conn, review_id)
    with transaction(conn):
        conn.execute(
            "UPDATE review SET archived_at = ? WHERE id = ?",
            (utc_now() if archived else None, review_id),
        )


def delete_review(conn: sqlite3.Connection, review_id: int) -> None:
    """Delete a review whose minutes are not approved: a test, a stopped one, a draft.

    Approved minutes belong to the minutes book and are never deleted one by
    one (only with their whole project). Who calls this checks it is not running.
    """
    with transaction(conn):
        if _status(conn, review_id)["status"] == "approved":
            raise ReviewStateError("Approved minutes are never deleted; archive them instead")
        conn.execute("DELETE FROM review WHERE id = ?", (review_id,))
    forget_deleted(conn)
