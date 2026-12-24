"""Runs a review, step by step.

1. Initial reports, one per speaker, blind.
2. Citation check (no AI), right after each statement, so whoever speaks
   next already sees which quotes were verified.
3. One secretary call: the findings of the reports, each once, and the first
   proposal per item (when validating, the decision itself is the proposal).
4. Rounds, about the findings and the proposal. If nothing is left to debate,
   the next round becomes the last one. Between rounds the review pauses so the person can ask for the
   floor, continue or adjourn. Speakers vote in the last round, each without
   seeing what the others say in it; adjourning makes the next round the last one.
5. Minutes, written by the secretary, as a draft.

Every call is logged as soon as it returns, and counts towards the cap even if
its answer is unusable. What it produced is saved right after. A review that
stops (call cap, error, closed app) resumes where it was: ``run`` again does
only what is missing.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import TypeVar

from asamblea.engine import moderator, prompts
from asamblea.engine.connections import get_connection, provider_for
from asamblea.engine.connections.base import (
    CompletionRequest,
    CompletionResult,
    ConnectionNotAvailable,
    Provider,
    ProviderError,
)
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.minutes import save_draft
from asamblea.engine.reviews import needs_proposal_call
from asamblea.engine.schemas import (
    DeepReading,
    InitialReport,
    MinutesDraft,
    ModelOutputError,
    ProposalDraft,
    ProposalText,
    ReadingItem,
    ReportItem,
    StatementAnswer,
    StatementItem,
    parse_answer,
)
from asamblea.engine.state import ReviewState, load_review
from asamblea.engine.store import ReviewStore, known_items

Answered = TypeVar("Answered", ReportItem, StatementItem, ProposalText, ReadingItem)
Event = dict
EventHandler = Callable[[Event], None]


_EVIDENCE_FIELDS = {"basis", "path", "line", "section", "quote"}


class CallLimitReached(Exception):
    """The review used all the calls it was allowed. Raise the cap and run again."""


class StoppedByPerson(Exception):
    """The person asked to stop. The review can be resumed where it was."""


class ReviewRunner:
    def __init__(
        self,
        conn: sqlite3.Connection,
        provider: Provider | None = None,
        on_event: EventHandler | None = None,
        wrap_provider: Callable[[Provider], Provider] | None = None,
        should_stop: Callable[[int], bool] | None = None,
    ) -> None:
        """provider: one to use instead of the review's connection (tests).
        wrap_provider: changes the connection's provider once found, for example to
        pace the demo so the debate can be followed on screen.
        should_stop: asked before every call, with the review's id. A call already
        made is never thrown away: the review stops before the next one."""
        self._should_stop = should_stop or (lambda review_id: False)
        self.conn = conn
        self.store = ReviewStore(conn)
        self._provider = provider
        self._wrap_provider = wrap_provider or (lambda provider: provider)
        self._on_event = on_event or (lambda event: None)
        self._files: dict[int, dict[str, str]] = {}  # review id -> the text of its files

    # --- public --------------------------------------------------------------------

    def run(self, review_id: int) -> ReviewState:
        """Advance the review as far as it can go. Safe to call again at any time."""
        state = self._load(review_id)
        if state.status in ("minutes_draft", "approved"):
            return state
        if state.status == "awaiting_person" and not state.adjourned:
            return state
        self.store.set_status(review_id, "running")
        try:
            self._advance(review_id)
        except CallLimitReached:
            self._stop(review_id, "call_limit")
        except StoppedByPerson:
            self._stop(review_id, "stopped_by_person")
        except (ModelOutputError, ProviderError, ConnectionNotAvailable) as error:
            self._stop(review_id, f"{type(error).__name__}: {error}")
        except Exception as error:
            # A bug: never leave the review looking as if it were still running.
            self._stop(review_id, f"internal_error: {type(error).__name__}")
            raise
        return self._load(review_id)

    def _load(self, review_id: int, before_round: int | None = None) -> ReviewState:
        """The review as it is now, read before each step because every answer changes it.
        Its files are stored when it is convened and never change: their text is read once.
        ``before_round``: the debate as it was when that round started."""
        files = self._files.get(review_id)
        if files is None:
            files = self._files[review_id] = load_review(self.conn, review_id).files
        return load_review(
            self.conn, review_id, with_contents=False, before_round=before_round
        ).model_copy(update={"files": files})

    # --- steps ---------------------------------------------------------------------

    def _advance(self, review_id: int) -> None:
        # A review cut between saving a statement and checking its citations: check them
        # before anything rests on them (an objection counts only with a verified one).
        self.store.check_citations(self._load(review_id))
        state = self._load(review_id)

        if state.deep_reading:
            if state.reading is None:
                self._deep_reading(state)
        else:
            for seat, profile in enumerate(state.speakers, start=1):
                if not state.statement_of(profile.id, 0):
                    call_id, answer = self._ask(
                        state, prompts.initial_report(state, profile), InitialReport,
                        _about_the_agenda(state),
                    )
                    self._save_report(state, profile.id, seat, call_id, answer)

            state = self._load(review_id)
            if not state.proposals:
                self._first_proposals(state)

        for round_number in range(1, state.rounds_planned + 1):
            state = self._load(review_id)
            if round_number > state.rounds_planned:
                break  # Adjourned or closed early: the last round was an earlier one.
            self._close_early(state, round_number)
            state = self._load(review_id)
            if round_number > state.rounds_allowed:
                # After a deep reading the person always decides whether the assembly meets.
                if state.pause_between_rounds or (state.deep_reading and round_number == 1):
                    self.store.set_status(review_id, "awaiting_person")
                    self._emit("awaiting_person", review_id, after_round=round_number - 1)
                    return
                self.store.allow_round(review_id, round_number)
            self._run_round(review_id, round_number)

        state = self._load(review_id)
        self.store.apply_amendments(moderator.undebated_amendments(state))
        self._write_minutes(review_id)

    def _deep_reading(self, state: ReviewState) -> None:
        """One call that reads everything: its findings, the proposal for each item and
        the order of work. When validating, the decision as taken stays as the first text
        and the reading's proposal comes after it."""
        def every_item(read: DeepReading) -> None:
            # Asked for again inside ``_ask``: a reading short of one item is not thrown
            # away, with its findings and its plan, before trying once more.
            given = {i.item for i in read.items}
            missing = sorted(i.position for i in state.items if i.position not in given)
            if missing:
                raise ModelOutputError(f"No proposal for agenda items {missing}")

        _, answer = self._ask(state, prompts.deep_reading(state), DeepReading, every_item)
        known = dict(known_items(state, answer.items))
        reading = {
            "summary": answer.summary,
            "verdicts": [
                {"item": state.position_of(item_id), "verdict": read.verdict}
                for item_id, read in known.items()
            ],
            "plan": [step.model_dump() for step in answer.plan],
            "assumptions": answer.assumptions,
        }
        proposed = {item_id: read.proposal for item_id, read in known.items()}
        with transaction(self.conn):
            version = 1
            if state.review_type == "validate_decision":
                decided = {item.id: item.description for item in state.items}
                self.store.save_proposals(decided, "decision")
                # A decision the reading leaves as it was stays the text on the table:
                # only a real change is a second version.
                version = 2
                proposed = {
                    item_id: text for item_id, text in proposed.items()
                    if not moderator.same_text(text, decided[item_id])
                }
            self.store.save_proposals(proposed, "secretary", version)
            for finding in answer.findings[: prompts.MAX_FINDINGS]:
                agenda = state.item_at(finding.item)
                if agenda:
                    # Nobody on the assembly raised it: it is there to be checked.
                    finding_id = self.store.insert_finding(state.id, agenda.id, finding.text, 0, [])
                    self.store.save_finding_evidence(state, finding_id, finding.evidence)
            self.store.save_reading(state.id, reading)
        self._emit("reading_ready", state.id)

    def _first_proposals(self, state: ReviewState) -> None:
        """One secretary call: the findings of the reports and the first proposals. When
        validating, the decision itself is the proposal and the call only lists findings."""
        _, answer = self._ask(state, prompts.proposal(state), ProposalDraft)
        if not needs_proposal_call(state.review_type):
            texts = {item.id: item.description for item in state.items}
            source = "decision"
        else:
            texts = {item_id: p.text for item_id, p in known_items(state, answer.items)}
            missing = {i.position for i in state.items if i.id not in texts}
            if missing:
                raise ModelOutputError(f"No proposal for items {sorted(missing)}")
            source = "secretary"
        speaker_ids = {p.id for p in state.speakers}
        with transaction(self.conn):
            self.store.save_proposals(texts, source)
            for finding in answer.findings[: prompts.MAX_FINDINGS]:
                agenda = state.item_at(finding.item)
                if agenda:
                    raised_by = [p for p in dict.fromkeys(finding.raised_by) if p in speaker_ids]
                    self.store.insert_finding(state.id, agenda.id, finding.text, 0, raised_by)
        self._emit("proposal_ready", state.id)

    def _close_early(self, state: ReviewState, round_number: int) -> None:
        """Before a round that is not the last starts: if nothing is left to debate, make
        it the last one. Decided once, before anyone speaks in it, so resuming agrees."""
        if not state.close_early or round_number >= state.rounds_planned:
            return
        if state.statements_in(round_number):
            return
        reason = moderator.nothing_to_debate(state, round_number - 1)
        if reason is None:
            return
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET rounds_planned = ?, closed_early = ?, updated_at = ? WHERE id = ?",
                (round_number, reason, utc_now(), state.id),
            )
        self._emit("closed_early", state.id, round=round_number, reason=reason)

    def _run_round(self, review_id: int, round_number: int) -> None:
        state = self._load(review_id)
        for turn, profile_id in enumerate(moderator.turn_order(state, round_number), start=1):
            state = self._load(review_id)
            if state.statement_of(profile_id, round_number):
                continue
            profile = state.speaker(profile_id)
            # The last round is blind: everyone gives their final word and votes without
            # seeing what the others say in it, so nobody votes after the first to speak.
            seen = state
            if round_number == state.final_round:
                seen = self._load(review_id, before_round=round_number)
            call_id, answer = self._ask(
                state, prompts.statement(seen, profile, round_number), StatementAnswer,
                _every_vote(state) if round_number == state.final_round else _about_the_agenda(state),
                lenient=True,
            )
            self._save_statement(state, profile_id, round_number, turn, call_id, answer)
        state = self._load(review_id)
        self.store.apply_amendments(moderator.resolve_amendments(state, round_number))
        self._emit("round_finished", review_id, round=round_number)

    def _write_minutes(self, review_id: int) -> None:
        state = self._load(review_id)
        if self.conn.execute("SELECT 1 FROM minutes WHERE review_id = ?", (review_id,)).fetchone():
            return
        outcomes = {item.id: moderator.item_outcome(state, item.id) for item in state.items}
        _, draft = self._ask(state, prompts.minutes(state, outcomes), MinutesDraft)
        with transaction(self.conn):
            save_draft(self.conn, state, draft, outcomes)
            self.conn.execute(
                "UPDATE review SET status = 'minutes_draft', updated_at = ? WHERE id = ?",
                (utc_now(), review_id),
            )
        self._emit("minutes_ready", review_id)

    # --- calls -----------------------------------------------------------------------

    def _provider_for(self, state: ReviewState) -> Provider:
        if self._provider is None:
            if state.connection_id is None:
                raise ConnectionNotAvailable("no connection")
            found = provider_for(get_connection(self.conn, state.connection_id))
            self._provider = self._wrap_provider(found)
        return self._provider

    def _ask(
        self, state: ReviewState, request: CompletionRequest, shape: type, check=None,
        lenient: bool = False,
    ):
        """One call and its answer, read. An answer that cannot be read, or that ``check``
        finds incomplete, is asked for once more, saying what was wrong with it: stopping
        the assembly would cost the same call on resuming, and the person's time besides.
        The second call counts too. ``lenient``: a second answer that can be read is taken
        as it comes, even if ``check`` still misses something."""
        call_id, result = self._call(state, request)
        try:
            answer = parse_answer(result.text, shape)
            if check:
                check(answer)
            return call_id, answer
        except ModelOutputError as error:
            again = request.model_copy(
                update={"prompt": request.prompt + prompts.unreadable_answer(str(error))}
            )
            call_id, result = self._call(state, again)
            answer = parse_answer(result.text, shape)
            if check and not lenient:
                check(answer)
            return call_id, answer

    def _call(
        self, state: ReviewState, request: CompletionRequest
    ) -> tuple[int, CompletionResult]:
        """Make one call within the cap, log it and return its log id and result."""
        used = self.conn.execute(
            "SELECT calls_made, max_calls FROM review WHERE id = ?", (state.id,)
        ).fetchone()
        if self._should_stop(state.id):
            raise StoppedByPerson()
        if used["max_calls"] is not None and used["calls_made"] >= used["max_calls"]:
            raise CallLimitReached()
        self._emit(
            "call_started", state.id, task=request.task, profile_id=request.speaker_id,
            round=request.round,
        )
        speaker = state.speaker(request.speaker_id) if request.speaker_id else None
        if speaker and speaker.model:
            # Each participant speaks with the model of their profile; the secretary with
            # the connection's.
            request = request.model_copy(update={"model": speaker.model})
        started = utc_now()
        try:
            result = self._provider_for(state).complete(request)
        except ProviderError as error:
            # A call that failed may still have been spent (a timeout, a usage error):
            # it counts towards the cap, so resuming again and again cannot go round it.
            with transaction(self.conn):
                failed = CompletionResult(text=f"[error] {error}", model=request.model or "")
                self.store.log_call(state, request, failed, started)
            raise
        with transaction(self.conn):
            call_id = self.store.log_call(state, request, result, started)
        return call_id, result

    # --- saving answers ------------------------------------------------------------------

    # --- status ----------------------------------------------------------------------

    def _save_report(
        self, state: ReviewState, profile_id: str, seat: int, call_id: int, answer: InitialReport
    ) -> None:
        self.store.save_report(state, profile_id, seat, call_id, answer)
        self._after_statement(state.id, 0, profile_id)

    def _save_statement(
        self, state: ReviewState, profile_id: str, round_number: int, turn: int, call_id: int,
        answer: StatementAnswer,
    ) -> None:
        self.store.save_statement(state, profile_id, round_number, turn, call_id, answer)
        self._after_statement(state.id, round_number, profile_id)

    def _after_statement(self, review_id: int, round_number: int, profile_id: str) -> None:
        # Citations are checked right away: whoever speaks next sees which were verified.
        self.store.check_citations(self._load(review_id))
        self._emit("statement_added", review_id, round=round_number, profile_id=profile_id)

    def _stop(self, review_id: int, reason: str) -> None:
        self.store.stop(review_id, reason)
        self._emit("interrupted", review_id, reason=reason)

    def _emit(self, kind: str, review_id: int, **data: object) -> None:
        self._on_event({"type": kind, "review_id": review_id, **data})


def _about_the_agenda(state: ReviewState):
    """An answer about no agenda item is asked for once more instead of stopping the
    assembly when it is saved."""
    def check(answer: InitialReport | StatementAnswer) -> None:
        known_items(state, answer.items)
    return check


def _every_vote(state: ReviewState):
    """For the last round: every agenda item answered, each with its vote."""
    def check(answer: StatementAnswer) -> None:
        voted = {i.item for i in answer.items if i.vote}
        missing = sorted(i.position for i in state.items if i.position not in voted)
        if missing:
            raise ModelOutputError(
                f"No vote for agenda items {missing}: this is the last round and every "
                "item needs your vote"
            )
    return check
