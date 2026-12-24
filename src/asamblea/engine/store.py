"""What a running review writes to the database.

The runner decides what happens next; this module only stores what happened: each call,
each statement with its stances, evidence, amendments and votes, the findings, the
versions of the proposal and the status of the review. Nothing here calls a model or
decides anything about the debate.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import TypeVar

from asamblea.engine import moderator
from asamblea.engine.citations import check_evidence
from asamblea.engine.connections.base import CompletionRequest, CompletionResult
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.schemas import (
    Evidence,
    FindingStance,
    InitialReport,
    ModelOutputError,
    ProposalText,
    ReadingItem,
    ReportItem,
    StatementAnswer,
    StatementItem,
)
from asamblea.engine.state import ReviewState

Answered = TypeVar("Answered", ReportItem, StatementItem, ProposalText, ReadingItem)

_EVIDENCE_FIELDS = {"basis", "path", "line", "section", "quote"}


def known_items(state: ReviewState, items: list[Answered]) -> list[tuple[int, Answered]]:
    """The answer's items about real agenda items, with the item's database id.

    Models give the item's number on the agenda; at least one must exist.
    """
    known = [(agenda.id, i) for i in items if (agenda := state.item_at(i.item))]
    if not known:
        raise ModelOutputError("The answer is not about any agenda item")
    return known


class ReviewStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def log_call(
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

    def set_status(self, review_id: int, status: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET status = ?, stop_reason = NULL, updated_at = ? WHERE id = ?",
                (status, utc_now(), review_id),
            )

    def allow_round(self, review_id: int, round_number: int) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET rounds_allowed = MAX(rounds_allowed, ?) WHERE id = ?",
                (round_number, review_id),
            )

    def stop(self, review_id: int, reason: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE review SET status = 'interrupted', stop_reason = ?, updated_at = ?"
                " WHERE id = ?",
                (reason, utc_now(), review_id),
            )

    def save_proposals(self, texts: dict[int, str], source: str, version: int = 1) -> None:
        """Runs inside a transaction."""
        for item_id, text in texts.items():
            self.conn.execute(
                "INSERT INTO proposal_version (agenda_item_id, version, text, source, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (item_id, version, text, source, utc_now()),
            )

    def save_reading(self, review_id: int, reading: dict) -> None:
        """What the deep reading said. Runs inside a transaction."""
        self.conn.execute(
            "UPDATE review SET reading = ?, updated_at = ? WHERE id = ?",
            (json.dumps(reading, ensure_ascii=False), utc_now(), review_id),
        )

    def insert_finding(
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

    def save_finding_evidence(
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

    def save_report(
        self, state: ReviewState, profile_id: str, seat: int, call_id: int, answer: InitialReport
    ) -> None:
        items = known_items(state, answer.items)
        with transaction(self.conn):
            # Reports are written blind, so their turn is simply the seat.
            statement_id = self._insert_statement(state, profile_id, 0, seat, call_id)
            for item_id, item in items:
                self._insert_stance(statement_id, item_id, item, None, item.risks)

    def save_statement(
        self,
        state: ReviewState,
        profile_id: str,
        round_number: int,
        turn: int,
        call_id: int,
        answer: StatementAnswer,
    ) -> None:
        items = known_items(state, answer.items)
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
            finding_id = self.insert_finding(state.id, agenda.id, new.text, round_number, [profile_id])
            # Whoever raises it backs it, with its evidence.
            backing = FindingStance(number=0, stance="support", reason=new.text, evidence=new.evidence)
            self._insert_stance(statement_id, agenda.id, backing, None, [], finding_id)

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

    def apply_amendments(self, decisions: list[moderator.AmendmentDecision]) -> None:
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

    def check_citations(self, state: ReviewState) -> None:
        """Check, without AI, every citation of the review not checked yet."""
        person_text = state.person_text()
        # Looking for each quote can take a while with much material: it is done before
        # the write lock is taken, which is then held only to store the results.
        results = []
        for statement in state.statements:
            for stance in statement.all_stances:
                for record in stance.evidence:
                    if record.check_status is not None:
                        continue
                    evidence = Evidence(**record.model_dump(include=_EVIDENCE_FIELDS))
                    result = check_evidence(evidence, state.files, person_text)
                    results.append((result.status, result.found_path, result.found_line, record.id))
        if not results:
            return
        with transaction(self.conn):
            self.conn.executemany(
                "UPDATE evidence SET check_status = ?, found_path = ?, found_line = ? WHERE id = ?",
                results,
            )
