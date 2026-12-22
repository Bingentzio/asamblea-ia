"""Runs a review, step by step.

1. Initial reports, one per speaker, blind.
2. Citation check (no AI).
3. First proposal per item: one secretary call, or the decision itself.
4. Rounds. Between rounds the review pauses so the person can ask for the
   floor, continue or adjourn. Speakers vote in the last round.
5. Minutes, written by the secretary, as a draft.

Every call is saved together with what it produced, in one transaction, so a
review that stops (call cap, error, closed app) resumes where it was: ``run``
again does only what is missing.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import TypeVar

from asamblea.engine import moderator, prompts
from asamblea.engine.citations import check_evidence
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
    Evidence,
    InitialReport,
    MinutesDraft,
    ModelOutputError,
    ProposalDraft,
    ReportItem,
    StatementAnswer,
    StatementItem,
    parse_answer,
)
from asamblea.engine.state import ReviewState, load_review

Item = TypeVar("Item", ReportItem, StatementItem)
Event = dict
EventHandler = Callable[[Event], None]


_EVIDENCE_FIELDS = {"basis", "path", "line", "section", "quote"}


class CallLimitReached(Exception):
    """The review used all the calls it was allowed. Raise the cap and run again."""


class ReviewRunner:
    def __init__(
        self,
        conn: sqlite3.Connection,
        provider: Provider | None = None,
        on_event: EventHandler | None = None,
    ) -> None:
        self.conn = conn
        self._provider = provider
        self._on_event = on_event or (lambda event: None)

    # --- public --------------------------------------------------------------------

    def run(self, review_id: int) -> ReviewState:
        """Advance the review as far as it can go. Safe to call again at any time."""
        state = load_review(self.conn, review_id)
        if state.status in ("minutes_draft", "approved"):
            return state
        if state.status == "awaiting_person" and not state.adjourned:
            return state
        self._set_status(review_id, "running")
        try:
            self._advance(review_id)
        except CallLimitReached:
            self._stop(review_id, "call_limit")
        except (ModelOutputError, ProviderError, ConnectionNotAvailable) as error:
            self._stop(review_id, f"{type(error).__name__}: {error}")
        return load_review(self.conn, review_id)

    # --- steps ---------------------------------------------------------------------

    def _advance(self, review_id: int) -> None:
        state = load_review(self.conn, review_id)

        for profile in state.speakers:
            if not state.statement_of(profile.id, 0):
                request = prompts.initial_report(state, profile)
                result = self._call(state, request, round_number=0)
                answer = parse_answer(result.text, InitialReport)
                self._save_report(state, profile.id, request, result, answer)
        self._check_citations(review_id)

        state = load_review(self.conn, review_id)
        if not state.proposals:
            self._first_proposals(state)

        for round_number in range(1, load_review(self.conn, review_id).rounds_planned + 1):
            state = load_review(self.conn, review_id)
            if state.adjourned:
                break
            if round_number > state.rounds_allowed:
                if state.pause_between_rounds:
                    self._set_status(review_id, "awaiting_person")
                    self._emit("awaiting_person", review_id, after_round=round_number - 1)
                    return
                self._allow_round(review_id, round_number)
            self._run_round(review_id, round_number)

        state = load_review(self.conn, review_id)
        self._apply_amendments(moderator.undebated_amendments(state))
        self._write_minutes(review_id)

    def _first_proposals(self, state: ReviewState) -> None:
        if not needs_proposal_call(state.review_type):
            texts = {item.id: item.description for item in state.items}
            self._save_proposals(texts, source="decision")
        else:
            request = prompts.proposal(state)
            result = self._call(state, request)
            answer = parse_answer(result.text, ProposalDraft)
            known = _item_ids(state)
            texts = {p.agenda_item_id: p.text for p in answer.items if p.agenda_item_id in known}
            missing = _item_ids(state) - texts.keys()
            if missing:
                raise ModelOutputError(f"No proposal for items {sorted(missing)}")
            self._save_proposals(texts, source="secretary", call=(state, request, result))
        self._emit("proposal_ready", state.id)

    def _run_round(self, review_id: int, round_number: int) -> None:
        state = load_review(self.conn, review_id)
        for turn, profile_id in enumerate(moderator.turn_order(state, round_number), start=1):
            state = load_review(self.conn, review_id)
            if state.statement_of(profile_id, round_number):
                continue
            profile = state.speaker(profile_id)
            request = prompts.statement(state, profile, round_number)
            result = self._call(state, request, round_number=round_number)
            answer = parse_answer(result.text, StatementAnswer)
            self._save_statement(state, profile_id, round_number, turn, request, result, answer)
        self._check_citations(review_id)
        state = load_review(self.conn, review_id)
        self._apply_amendments(moderator.resolve_amendments(state, round_number))
        self._emit("round_finished", review_id, round=round_number)

    def _write_minutes(self, review_id: int) -> None:
        state = load_review(self.conn, review_id)
        if self.conn.execute("SELECT 1 FROM minutes WHERE review_id = ?", (review_id,)).fetchone():
            return
        outcomes = {item.id: moderator.item_outcome(state, item.id) for item in state.items}
        request = prompts.minutes(state, outcomes)
        result = self._call(state, request)
        draft = parse_answer(result.text, MinutesDraft)
        with transaction(self.conn):
            self._log_call(state, request, result)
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
            self._provider = provider_for(get_connection(self.conn, state.connection_id))
        return self._provider

    def _call(
        self, state: ReviewState, request: CompletionRequest, round_number: int | None = None
    ) -> CompletionResult:
        used = self.conn.execute(
            "SELECT calls_made, max_calls FROM review WHERE id = ?", (state.id,)
        ).fetchone()
        if used["max_calls"] is not None and used["calls_made"] >= used["max_calls"]:
            raise CallLimitReached()
        self._emit(
            "call_started", state.id, task=request.task, profile_id=request.speaker_id,
            round=round_number,
        )
        return self._provider_for(state).complete(request)

    def _log_call(
        self,
        state: ReviewState,
        request: CompletionRequest,
        result: CompletionResult,
        round_number: int | None = None,
    ) -> int:
        """Must run inside the transaction that saves what the call produced."""
        call_id = self.conn.execute(
            "INSERT INTO call_log (review_id, task, profile_id, round, system, prompt, response,"
            " model, is_demo, input_tokens, output_tokens, cost, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                state.id,
                request.task,
                request.speaker_id,
                round_number,
                request.system,
                request.prompt,
                result.text,
                result.model,
                int(result.is_demo),
                result.input_tokens,
                result.output_tokens,
                result.cost,
                utc_now(),
            ),
        ).lastrowid
        self.conn.execute(
            "UPDATE review SET calls_made = calls_made + 1, updated_at = ? WHERE id = ?",
            (utc_now(), state.id),
        )
        return call_id

    # --- saving answers ------------------------------------------------------------------

    def _insert_statement(
        self, state: ReviewState, profile_id: str, round_number: int, turn: int, call_id: int
    ) -> int:
        return self.conn.execute(
            "INSERT INTO statement (review_id, round, turn, profile_id, call_id, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (state.id, round_number, turn, profile_id, call_id, utc_now()),
        ).lastrowid

    def _insert_stance(
        self,
        statement_id: int,
        item: ReportItem | StatementItem,
        target: str | None,
        risks: list[str],
    ) -> int:
        # Initial reports have no position changes; debate statements may have.
        changed = isinstance(item, StatementItem) and item.changed_position
        convinced_by = item.convinced_by if isinstance(item, StatementItem) else None
        stance_id = self.conn.execute(
            "INSERT INTO stance (statement_id, agenda_item_id, stance, target_profile_id, reason,"
            " risks, changed_position, convinced_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                statement_id,
                item.agenda_item_id,
                item.stance,
                target,
                item.reason,
                json.dumps(risks, ensure_ascii=False),
                int(changed),
                convinced_by,
            ),
        ).lastrowid
        for evidence in item.evidence:
            self.conn.execute(
                "INSERT INTO evidence (stance_id, basis, path, line, section, quote)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (stance_id, evidence.basis, evidence.path, evidence.line, evidence.section, evidence.quote),
            )
        return stance_id

    def _save_report(
        self,
        state: ReviewState,
        profile_id: str,
        request: CompletionRequest,
        result: CompletionResult,
        answer: InitialReport,
    ) -> None:
        items = _known_items(state, answer.items)
        with transaction(self.conn):
            call_id = self._log_call(state, request, result, round_number=0)
            statement_id = self._insert_statement(state, profile_id, 0, _next_turn(state, 0), call_id)
            for item in items:
                self._insert_stance(statement_id, item, None, item.risks)
        self._emit("statement_added", state.id, round=0, profile_id=profile_id)

    def _save_statement(
        self,
        state: ReviewState,
        profile_id: str,
        round_number: int,
        turn: int,
        request: CompletionRequest,
        result: CompletionResult,
        answer: StatementAnswer,
    ) -> None:
        items = _known_items(state, answer.items)
        speaker_ids = {p.id for p in state.speakers}
        pending = {a.id: a for a in state.amendments if a.status == "pending"}
        is_final = round_number == state.final_round
        with transaction(self.conn):
            call_id = self._log_call(state, request, result, round_number)
            statement_id = self._insert_statement(state, profile_id, round_number, turn, call_id)
            for item in items:
                target = item.target if item.target in speaker_ids - {profile_id} else None
                stance_id = self._insert_stance(statement_id, item, target, [])
                # Amendments of the last round are kept but not debated: they end
                # up as alternatives in the minutes.
                if item.amendment:
                    self.conn.execute(
                        "INSERT INTO amendment (stance_id, agenda_item_id, round, old_text,"
                        " new_text, reason) VALUES (?, ?, ?, ?, ?, ?)",
                        (stance_id, item.agenda_item_id, round_number, item.amendment.old_text,
                         item.amendment.new_text, item.amendment.reason),
                    )
                for amendment_id in item.objects_to_amendments:
                    amendment = pending.get(amendment_id)
                    if amendment and amendment.proposer_id != profile_id:
                        self.conn.execute(
                            "INSERT OR IGNORE INTO amendment_objection (amendment_id, statement_id)"
                            " VALUES (?, ?)",
                            (amendment_id, statement_id),
                        )
                if is_final:
                    vote = item.vote.vote if item.vote else "abstain"
                    reason = item.vote.reason if item.vote else ""
                    self.conn.execute(
                        "INSERT OR REPLACE INTO vote (agenda_item_id, voter_kind, voter_id, vote,"
                        " reason, created_at) VALUES (?, 'speaker', ?, ?, ?, ?)",
                        (item.agenda_item_id, profile_id, vote, reason, utc_now()),
                    )
        self._emit("statement_added", state.id, round=round_number, profile_id=profile_id)

    def _save_proposals(
        self,
        texts: dict[int, str],
        source: str,
        call: tuple[ReviewState, CompletionRequest, CompletionResult] | None = None,
    ) -> None:
        with transaction(self.conn):
            if call:
                self._log_call(*call)
            for item_id, text in texts.items():
                self.conn.execute(
                    "INSERT INTO proposal_version (agenda_item_id, version, text, source, created_at)"
                    " VALUES (?, 1, ?, ?, ?)",
                    (item_id, text, source, utc_now()),
                )

    def _apply_amendments(self, decisions: list[moderator.AmendmentDecision]) -> None:
        if not decisions:
            return
        with transaction(self.conn):
            for decision in decisions:
                self.conn.execute(
                    "UPDATE amendment SET status = ?, resolution = ? WHERE id = ?",
                    (decision.status, decision.resolution, decision.amendment_id),
                )
                if decision.status == "incorporated":
                    version = self.conn.execute(
                        "SELECT COALESCE(MAX(version), 0) + 1 FROM proposal_version"
                        " WHERE agenda_item_id = ?",
                        (decision.agenda_item_id,),
                    ).fetchone()[0]
                    self.conn.execute(
                        "INSERT INTO proposal_version (agenda_item_id, version, text, source,"
                        " amendment_id, created_at) VALUES (?, ?, ?, 'amendment', ?, ?)",
                        (decision.agenda_item_id, version, decision.proposal_after,
                         decision.amendment_id, utc_now()),
                    )

    def _check_citations(self, review_id: int) -> None:
        state = load_review(self.conn, review_id)
        person_text = state.person_text()
        with transaction(self.conn):
            for statement in state.statements:
                for stance in statement.stances:
                    for record in stance.evidence:
                        if record.check_status is not None:
                            continue
                        evidence = Evidence(**record.model_dump(include=_EVIDENCE_FIELDS))
                        result = check_evidence(evidence, state.files, person_text)
                        self.conn.execute(
                            "UPDATE evidence SET check_status = ?, found_path = ?, found_line = ?"
                            " WHERE id = ?",
                            (result.status, result.found_path, result.found_line, record.id),
                        )

    # --- status ----------------------------------------------------------------------

    def _set_status(self, review_id: int, status: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET status = ?, stop_reason = NULL, updated_at = ? WHERE id = ?",
                (status, utc_now(), review_id),
            )

    def _allow_round(self, review_id: int, round_number: int) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET rounds_allowed = MAX(rounds_allowed, ?) WHERE id = ?",
                (round_number, review_id),
            )

    def _stop(self, review_id: int, reason: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET status = 'interrupted', stop_reason = ?, updated_at = ?"
                " WHERE id = ?",
                (reason, utc_now(), review_id),
            )
        self._emit("interrupted", review_id, reason=reason)

    def _emit(self, kind: str, review_id: int, **data: object) -> None:
        self._on_event({"type": kind, "review_id": review_id, **data})


def _item_ids(state: ReviewState) -> set[int]:
    return {item.id for item in state.items}


def _known_items(state: ReviewState, items: list[Item]) -> list[Item]:
    """Keep the answer's items about real agenda items; at least one is needed."""
    known = [i for i in items if i.agenda_item_id in _item_ids(state)]
    if not known:
        raise ModelOutputError("The answer is not about any agenda item")
    return known


def _next_turn(state: ReviewState, round_number: int) -> int:
    return len(state.statements_in(round_number)) + 1
