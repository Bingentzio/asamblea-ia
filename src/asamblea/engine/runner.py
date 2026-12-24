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

import json
import re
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
    DeepReading,
    Evidence,
    FindingStance,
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

Answered = TypeVar("Answered", ReportItem, StatementItem, ProposalText, ReadingItem)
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
        wrap_provider: Callable[[Provider], Provider] | None = None,
    ) -> None:
        """provider: one to use instead of the review's connection (tests).
        wrap_provider: changes the connection's provider once found, for example to
        pace the demo so the debate can be followed on screen."""
        self.conn = conn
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
        self._set_status(review_id, "running")
        try:
            self._advance(review_id)
        except CallLimitReached:
            self._stop(review_id, "call_limit")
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
                    self._set_status(review_id, "awaiting_person")
                    self._emit("awaiting_person", review_id, after_round=round_number - 1)
                    return
                self._allow_round(review_id, round_number)
            self._run_round(review_id, round_number)

        state = self._load(review_id)
        self._apply_amendments(moderator.undebated_amendments(state))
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
        known = dict(_known_items(state, answer.items))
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
                self._save_proposals(decided, "decision")
                # A decision the reading leaves as it was stays the text on the table:
                # only a real change is a second version.
                version = 2
                proposed = {
                    item_id: text for item_id, text in proposed.items()
                    if not moderator.same_text(text, decided[item_id])
                }
            self._save_proposals(proposed, "secretary", version)
            for finding in answer.findings[: prompts.MAX_FINDINGS]:
                agenda = state.item_at(finding.item)
                if agenda:
                    # Nobody on the assembly raised it: it is there to be checked.
                    finding_id = self._insert_finding(state.id, agenda.id, finding.text, 0, [])
                    self._save_finding_evidence(state, finding_id, finding.evidence)
            self.conn.execute(
                "UPDATE review SET reading = ?, updated_at = ? WHERE id = ?",
                (json.dumps(reading, ensure_ascii=False), utc_now(), state.id),
            )
        self._emit("reading_ready", state.id)

    def _first_proposals(self, state: ReviewState) -> None:
        """One secretary call: the findings of the reports and the first proposals. When
        validating, the decision itself is the proposal and the call only lists findings."""
        _, answer = self._ask(state, prompts.proposal(state), ProposalDraft)
        if not needs_proposal_call(state.review_type):
            texts = {item.id: item.description for item in state.items}
            source = "decision"
        else:
            texts = {item_id: p.text for item_id, p in _known_items(state, answer.items)}
            missing = {i.position for i in state.items if i.id not in texts}
            if missing:
                raise ModelOutputError(f"No proposal for items {sorted(missing)}")
            source = "secretary"
        speaker_ids = {p.id for p in state.speakers}
        with transaction(self.conn):
            self._save_proposals(texts, source)
            for finding in answer.findings[: prompts.MAX_FINDINGS]:
                agenda = state.item_at(finding.item)
                if agenda:
                    raised_by = [p for p in dict.fromkeys(finding.raised_by) if p in speaker_ids]
                    self._insert_finding(state.id, agenda.id, finding.text, 0, raised_by)
        self._emit("proposal_ready", state.id)

    def _insert_finding(
        self, review_id: int, agenda_item_id: int, text: str, round_number: int, raised_by: list[str]
    ) -> int:
        """Store a finding with the next number of its review. Runs inside a transaction."""
        number = self.conn.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM finding WHERE review_id = ?", (review_id,)
        ).fetchone()[0]
        return self.conn.execute(
            "INSERT INTO finding (review_id, agenda_item_id, number, text, round, raised_by)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (review_id, agenda_item_id, number, text, round_number, json.dumps(raised_by)),
        ).lastrowid

    def _save_finding_evidence(
        self, state: ReviewState, finding_id: int, evidence: list[Evidence]
    ) -> None:
        """Where the reading says it saw a finding, checked at once against what was sent."""
        person_text = state.person_text()
        for cited in evidence:
            result = check_evidence(cited, state.files, person_text)
            self.conn.execute(
                "INSERT INTO finding_evidence (finding_id, basis, path, line, section, quote,"
                " check_status, found_path, found_line) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (finding_id, cited.basis, cited.path, cited.line, cited.section, cited.quote,
                 result.status, result.found_path, result.found_line),
            )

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
        self._apply_amendments(moderator.resolve_amendments(state, round_number))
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
                self._log_call(state, request, failed, started)
            raise
        with transaction(self.conn):
            call_id = self._log_call(state, request, result, started)
        return call_id, result

    def _log_call(
        self,
        state: ReviewState,
        request: CompletionRequest,
        result: CompletionResult,
        started_at: str | None = None,
    ) -> int:
        """Record the call and count it. Runs inside a transaction."""
        call_id = self.conn.execute(
            "INSERT INTO call_log (review_id, task, profile_id, round, system, prompt, response,"
            " model, is_demo, input_tokens, cache_read_tokens, output_tokens, cost, created_at,"
            " started_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                state.id,
                request.task,
                request.speaker_id,
                request.round,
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
                started_at,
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

    def _with_names(self, statement_id: int, said: str) -> str:
        """Models name other speakers by their identifier ("senior-developer"); the person
        reads names."""
        rows = self.conn.execute(
            "SELECT rs.profile_id, rs.profile_snapshot FROM review_speaker rs JOIN statement s"
            " ON s.review_id = rs.review_id WHERE s.id = ?",
            (statement_id,),
        ).fetchall()
        # Longest first: one identifier can be the start of another.
        for row in sorted(rows, key=lambda r: -len(r["profile_id"])):
            name = json.loads(row["profile_snapshot"]).get("name")
            if name:
                said = re.sub(rf"(?<![\w-]){re.escape(row['profile_id'])}(?![\w-])", name, said)
        return said

    def _insert_stance(
        self,
        statement_id: int,
        agenda_item_id: int,
        item: ReportItem | StatementItem | FindingStance,
        target: str | None,
        risks: list[str],
        finding_id: int | None = None,
    ) -> int:
        # Initial reports have no position changes; debate statements may have.
        changed = isinstance(item, StatementItem) and item.changed_position
        convinced_by = item.convinced_by if isinstance(item, StatementItem) else None
        if convinced_by:
            convinced_by = self._with_names(statement_id, convinced_by)
        stance_id = self.conn.execute(
            "INSERT INTO stance (statement_id, agenda_item_id, stance, target_profile_id, reason,"
            " risks, changed_position, convinced_by, finding_id, amendment_left_out)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                statement_id,
                agenda_item_id,
                item.stance,
                target,
                item.reason,
                json.dumps(risks, ensure_ascii=False),
                int(changed),
                convinced_by,
                finding_id,
                int(isinstance(item, StatementItem) and item.amendment_left_out),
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
        self, state: ReviewState, profile_id: str, seat: int, call_id: int, answer: InitialReport
    ) -> None:
        items = _known_items(state, answer.items)
        with transaction(self.conn):
            # Reports are written blind, so their turn is simply the seat.
            statement_id = self._insert_statement(state, profile_id, 0, seat, call_id)
            for item_id, item in items:
                self._insert_stance(statement_id, item_id, item, None, item.risks)
        self._check_citations(state.id)
        self._emit("statement_added", state.id, round=0, profile_id=profile_id)

    def _save_statement(
        self,
        state: ReviewState,
        profile_id: str,
        round_number: int,
        turn: int,
        call_id: int,
        answer: StatementAnswer,
    ) -> None:
        items = _known_items(state, answer.items)
        speaker_ids = {p.id for p in state.speakers}
        # Models name amendments by their number in the review; only pending ones
        # of someone else can be supported or objected to.
        pending = {
            a.number: a for a in state.amendments
            if a.status == "pending" and a.proposer_id != profile_id
        }
        is_final = round_number == state.final_round
        with transaction(self.conn):
            statement_id = self._insert_statement(state, profile_id, round_number, turn, call_id)
            for item_id, item in items:
                target = item.target if item.target in speaker_ids - {profile_id} else None
                stance_id = self._insert_stance(statement_id, item_id, item, target, [])
                # Amendments of the last round are kept but not debated: they end
                # up as alternatives in the minutes.
                if item.amendment:
                    self.conn.execute(
                        "INSERT INTO amendment (stance_id, agenda_item_id, round, old_text,"
                        " new_text, reason, effort) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (stance_id, item_id, round_number, item.amendment.old_text,
                         item.amendment.new_text, item.amendment.reason, item.amendment.effort),
                    )
                objected = {n for n in item.objects_to_amendments if n in pending}
                # Objecting wins over supporting the same amendment.
                supported = {n for n in item.supports_amendments if n in pending} - objected
                for table, numbers in (("amendment_objection", objected), ("amendment_support", supported)):
                    for number in sorted(numbers):
                        self.conn.execute(
                            f"INSERT OR IGNORE INTO {table} (amendment_id, statement_id) VALUES (?, ?)",
                            (pending[number].id, statement_id),
                        )
                if is_final and item.vote:
                    # Whoever gives no vote did not vote: an abstention nobody cast is
                    # never written down. The minutes say who did not vote.
                    self.conn.execute(
                        "INSERT OR REPLACE INTO vote (agenda_item_id, voter_kind, voter_id, vote,"
                        " reason, prefers, created_at) VALUES (?, 'speaker', ?, ?, ?, ?, ?)",
                        (item_id, profile_id, item.vote.vote, item.vote.reason,
                         item.vote.prefers.strip(), utc_now()),
                    )
            self._save_findings(state, profile_id, round_number, statement_id, answer)
        self._check_citations(state.id)
        self._emit("statement_added", state.id, round=round_number, profile_id=profile_id)

    def _save_proposals(self, texts: dict[int, str], source: str, version: int = 1) -> None:
        """Runs inside a transaction."""
        for item_id, text in texts.items():
            self.conn.execute(
                "INSERT INTO proposal_version (agenda_item_id, version, text, source, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (item_id, version, text, source, utc_now()),
            )

    def _save_findings(
        self, state: ReviewState, profile_id: str, round_number: int, statement_id: int,
        answer: StatementAnswer,
    ) -> None:
        """What a statement says about findings, and the new ones it raises. In a transaction."""
        if state.votes_only(round_number):
            return  # Only the final word and the vote: nobody could answer anything else.
        seen: set[int] = set()
        for said in answer.findings:
            finding = state.finding_numbered(said.number)
            if finding is None or finding.number in seen:
                continue
            # Agreeing is not checking: a confirmation counts only with where it was seen.
            if said.stance == "support" and not any(e.basis != "assumption" for e in said.evidence):
                continue
            seen.add(finding.number)
            self._insert_stance(statement_id, finding.agenda_item_id, said, None, [], finding.id)
        if round_number == state.final_round:
            return  # Nobody could answer a finding raised in the last round.
        for new in answer.new_findings:
            agenda = state.item_at(new.item)
            if agenda is None:
                continue
            finding_id = self._insert_finding(state.id, agenda.id, new.text, round_number, [profile_id])
            # Whoever raises it backs it, with its evidence.
            backing = FindingStance(number=0, stance="support", reason=new.text, evidence=new.evidence)
            self._insert_stance(statement_id, agenda.id, backing, None, [], finding_id)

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
        state = self._load(review_id)
        person_text = state.person_text()
        with transaction(self.conn):
            for statement in state.statements:
                for stance in statement.all_stances:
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


def _about_the_agenda(state: ReviewState):
    """An answer about no agenda item is asked for once more instead of stopping the
    assembly when it is saved."""
    def check(answer: InitialReport | StatementAnswer) -> None:
        _known_items(state, answer.items)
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


def _known_items(state: ReviewState, items: list[Answered]) -> list[tuple[int, Answered]]:
    """The answer's items about real agenda items, with the item's database id.

    Models give the item's number on the agenda; at least one must exist.
    """
    known = [(agenda.id, i) for i in items if (agenda := state.item_at(i.item))]
    if not known:
        raise ModelOutputError("The answer is not about any agenda item")
    return known

