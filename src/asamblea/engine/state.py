"""Everything known about a review, loaded from the database in one go.

The runner, the moderator, the prompts and the minutes read this snapshot;
only the runner and ``reviews`` write to the database.
"""

from __future__ import annotations

import json
import sqlite3

from pydantic import BaseModel

from asamblea.engine.errors import NotFound
from asamblea.engine.profiles import Profile


class AgendaItem(BaseModel):
    id: int
    position: int
    title: str
    description: str = ""


class EvidenceRecord(BaseModel):
    id: int
    basis: str
    path: str | None = None
    line: int | None = None
    section: str | None = None
    quote: str | None = None
    check_status: str | None = None
    found_path: str | None = None
    found_line: int | None = None


class AmendmentRecord(BaseModel):
    id: int
    # 1, 2, 3... within the review, in the order they were presented. Prompts
    # and the interface use it; ``id`` is only for the database.
    number: int
    agenda_item_id: int
    round: int
    proposer_id: str
    old_text: str
    new_text: str
    reason: str = ""
    effort: str = ""
    status: str = "pending"
    resolution: str | None = None
    # Each speaker counts once, with the last thing they said about it: who objected in
    # round 1 and supported in round 2 is a supporter.
    objected_by: list[str] = []
    supported_by: list[str] = []
    # Since which statement each speaker backs it, the proposer included.
    backed_since: dict[str, int] = {}


class FindingRecord(BaseModel):
    """A claim of the reports or the debate, said once. The rounds are about them."""

    id: int
    # 1, 2, 3... within the review; prompts and the interface use it.
    number: int
    agenda_item_id: int
    text: str
    # 0: from the initial reports; N: raised in round N.
    round: int = 0
    raised_by: list[str] = []
    # Only for the findings of a deep reading: where it says it saw them.
    evidence: list[EvidenceRecord] = []


class StanceRecord(BaseModel):
    id: int
    agenda_item_id: int
    # The number of the finding the stance is about; None when it is about the proposal.
    finding: int | None = None
    stance: str
    target: str | None = None
    reason: str
    risks: list[str] = []
    changed_position: bool = False
    convinced_by: str | None = None
    evidence: list[EvidenceRecord] = []
    amendment: AmendmentRecord | None = None
    # An amendment came with the statement but could not be read, so it was not presented.
    amendment_left_out: bool = False


class StatementRecord(BaseModel):
    id: int
    round: int
    turn: int
    profile_id: str
    # On the proposal of each item.
    stances: list[StanceRecord] = []
    # On findings: confirmed (support), qualified or rebutted.
    findings: list[StanceRecord] = []

    @property
    def all_stances(self) -> list[StanceRecord]:
        return self.stances + self.findings

    def stance_on(self, agenda_item_id: int) -> StanceRecord | None:
        return next((s for s in self.stances if s.agenda_item_id == agenda_item_id), None)


class VoteRecord(BaseModel):
    agenda_item_id: int
    voter_kind: str
    voter_id: str
    vote: str
    reason: str = ""
    # Exploring options: the option this voter would choose.
    prefers: str = ""


class PersonNote(BaseModel):
    after_round: int
    kind: str
    text: str


class ReviewState(BaseModel):
    id: int
    project_id: int
    project_name: str
    project_context: str
    project_priorities: str
    question: str
    review_type: str
    status: str
    stop_reason: str | None
    archived: bool
    connection_id: int | None
    language: str
    rounds_planned: int
    rounds_allowed: int
    pause_between_rounds: bool
    adjourned: bool
    # Go to the last round as soon as nothing is left to debate, and why it was done.
    close_early: bool = False
    closed_early: str | None = None
    # A deep reading comes first and the assembly debates its proposal, without initial
    # reports; and what the reading said, once it is done.
    deep_reading: bool = False
    # Hours of work the person has for what is decided; None when they gave no limit.
    hours_available: float | None = None
    reading: dict | None = None
    max_calls: int | None
    calls_made: int
    code_commits: dict[str, str]
    context_left_out: list[str]
    items: list[AgendaItem]
    speakers: list[Profile]
    files: dict[str, str]
    # Stored files that did not fit whole in the initial reports: speakers open
    # them with their tools (Claude Code). Empty for connections without tools.
    files_on_request: list[str]
    # Library documents sent in pieces: path -> line ranges (1-based, inclusive). The
    # rest of their text is left blank, so line numbers match the document that day.
    file_fragments: dict[str, list[list[int]]] = {}
    statements: list[StatementRecord]
    findings: list[FindingRecord] = []
    proposals: dict[int, str]
    proposal_versions: dict[int, int]
    # The first text of each item: when validating, the decision as it was taken.
    original_proposals: dict[int, str] = {}
    amendments: list[AmendmentRecord]
    votes: list[VoteRecord]
    notes: list[PersonNote]

    # --- convenience -------------------------------------------------------

    def speaker(self, profile_id: str) -> Profile | None:
        return next((p for p in self.speakers if p.id == profile_id), None)

    def item_at(self, position: int) -> AgendaItem | None:
        """The agenda item with this number (1, 2, 3), as prompts and the person see it."""
        return next((i for i in self.items if i.position == position), None)

    def finding_numbered(self, number: int) -> FindingRecord | None:
        return next((f for f in self.findings if f.number == number), None)

    def position_of(self, agenda_item_id: int) -> int:
        return next(i.position for i in self.items if i.id == agenda_item_id)

    def statements_in(self, round_number: int) -> list[StatementRecord]:
        return sorted((s for s in self.statements if s.round == round_number), key=lambda s: s.turn)

    def statement_of(self, profile_id: str, round_number: int) -> StatementRecord | None:
        return next(
            (s for s in self.statements if s.profile_id == profile_id and s.round == round_number),
            None,
        )

    @property
    def last_completed_round(self) -> int:
        """Highest debate round in which every speaker has spoken (0 when none)."""
        done = 0
        for number in range(1, self.rounds_planned + 1):
            if len(self.statements_in(number)) == len(self.speakers):
                done = number
            else:
                break
        return done

    @property
    def final_round(self) -> int:
        """The round in which speakers vote."""
        return self.rounds_planned

    def votes_only(self, round_number: int) -> bool:
        """Whether a round is only for the final word and the vote. The last round is blind,
        so what it said about a finding could not be answered; with a single round it is
        also the only one in which findings can be checked."""
        return round_number == self.final_round and round_number > 1

    def person_text(self) -> str:
        """What the person has said: question, agenda and notes. Used to check citations."""
        parts = [self.question, self.project_context]
        parts += [f"{i.title} {i.description}" for i in self.items]
        parts += [n.text for n in self.notes]
        return "\n".join(parts)


def load_review(
    conn: sqlite3.Connection,
    review_id: int,
    with_contents: bool = True,
    before_round: int | None = None,
) -> ReviewState:
    """Everything about a review, read in one go: the engine and the screens work from it.
    The screens only list the files sent: ``with_contents=False`` leaves their text out.

    ``before_round`` gives the debate as it was when that round started: nothing said in
    it or later. The last round is prepared with it, so nobody sees the others' final word.
    """
    until = before_round if before_round is not None else _NO_LIMIT
    row = conn.execute(
        "SELECT r.*, p.name AS project_name, p.context AS project_context,"
        " p.priorities AS project_priorities"
        " FROM review r JOIN project p ON p.id = r.project_id WHERE r.id = ?",
        (review_id,),
    ).fetchone()
    if row is None:
        raise NotFound(review_id)

    files, files_on_request, file_fragments = _load_files(conn, review_id, with_contents)
    amendments_by_stance = _load_amendments(conn, review_id, until)
    statements = _load_statements(conn, review_id, amendments_by_stance, until)
    proposals, versions, originals = _load_proposals(conn, review_id)

    return ReviewState(
        id=row["id"],
        project_id=row["project_id"],
        project_name=row["project_name"],
        project_context=row["project_context"],
        project_priorities=row["project_priorities"],
        question=row["question"],
        review_type=row["review_type"],
        status=row["status"],
        stop_reason=row["stop_reason"],
        archived=row["archived_at"] is not None,
        connection_id=row["connection_id"],
        language=row["language"],
        rounds_planned=row["rounds_planned"],
        rounds_allowed=row["rounds_allowed"],
        pause_between_rounds=bool(row["pause_between_rounds"]),
        adjourned=bool(row["adjourned"]),
        close_early=bool(row["close_early"]),
        closed_early=row["closed_early"],
        deep_reading=bool(row["deep_reading"]),
        hours_available=row["hours_available"],
        reading=json.loads(row["reading"]) if row["reading"] else None,
        max_calls=row["max_calls"],
        calls_made=row["calls_made"],
        code_commits=json.loads(row["code_commits"]),
        context_left_out=json.loads(row["context_left_out"]),
        items=_load_agenda(conn, review_id),
        speakers=_load_speakers(conn, review_id),
        files=files,
        files_on_request=files_on_request,
        file_fragments=file_fragments,
        statements=statements,
        findings=_load_findings(conn, review_id, until),
        proposals=proposals,
        proposal_versions=versions,
        original_proposals=originals,
        amendments=list(amendments_by_stance.values()),
        votes=_load_votes(conn, review_id),
        notes=_load_notes(conn, review_id),
    )


_NO_LIMIT = 1_000_000  # a round number no review reaches


def _load_agenda(conn: sqlite3.Connection, review_id: int) -> list[AgendaItem]:
    return [
        AgendaItem(id=r["id"], position=r["position"], title=r["title"], description=r["description"])
        for r in conn.execute(
            "SELECT * FROM agenda_item WHERE review_id = ? ORDER BY position", (review_id,)
        )
    ]


def _load_speakers(conn: sqlite3.Connection, review_id: int) -> list[Profile]:
    """The speakers as they were when the review was convened, in seating order."""
    return [
        Profile.model_validate_json(r["profile_snapshot"])
        for r in conn.execute(
            "SELECT profile_snapshot FROM review_speaker WHERE review_id = ? ORDER BY position",
            (review_id,),
        )
    ]


def _load_findings(conn: sqlite3.Connection, review_id: int, until: int) -> list[FindingRecord]:
    """Findings raised before round ``until``, each with the citations of the reading."""
    cited: dict[int, list[EvidenceRecord]] = {}
    for r in conn.execute(
        "SELECT e.* FROM finding_evidence e JOIN finding f ON f.id = e.finding_id"
        " WHERE f.review_id = ? ORDER BY e.id",
        (review_id,),
    ):
        fields = {k: r[k] for k in r.keys() if k != "finding_id"}
        cited.setdefault(r["finding_id"], []).append(EvidenceRecord(**fields))
    return [
        FindingRecord(
            id=r["id"], number=r["number"], agenda_item_id=r["agenda_item_id"], text=r["text"],
            round=r["round"], raised_by=json.loads(r["raised_by"]), evidence=cited.get(r["id"], []),
        )
        for r in conn.execute(
            "SELECT * FROM finding WHERE review_id = ? AND round < ? ORDER BY number",
            (review_id, until),
        )
    ]


def _load_votes(conn: sqlite3.Connection, review_id: int) -> list[VoteRecord]:
    return [
        VoteRecord(
            agenda_item_id=r["agenda_item_id"],
            voter_kind=r["voter_kind"],
            voter_id=r["voter_id"],
            vote=r["vote"],
            reason=r["reason"],
            prefers=r["prefers"],
        )
        for r in conn.execute(
            "SELECT v.* FROM vote v JOIN agenda_item a ON a.id = v.agenda_item_id"
            " WHERE a.review_id = ? ORDER BY v.id",
            (review_id,),
        )
    ]


def _load_notes(conn: sqlite3.Connection, review_id: int) -> list[PersonNote]:
    return [
        PersonNote(after_round=r["after_round"], kind=r["kind"], text=r["text"])
        for r in conn.execute(
            "SELECT * FROM person_note WHERE review_id = ? ORDER BY id", (review_id,)
        )
    ]


def _load_files(
    conn: sqlite3.Connection, review_id: int, with_contents: bool = True
) -> tuple[dict[str, str], list[str], dict[str, list[list[int]]]]:
    """The files sent, path -> text; those sent only on request (not whole); and the
    line ranges of library documents sent in pieces."""
    files: dict[str, str] = {}
    files_on_request: list[str] = []
    fragments: dict[str, list[list[int]]] = {}
    content = "content" if with_contents else "''"
    for r in conn.execute(
        f"SELECT path, {content} AS content, sent_whole, fragments"
        " FROM review_file WHERE review_id = ? ORDER BY path",
        (review_id,),
    ):
        files[r["path"]] = r["content"]
        if not r["sent_whole"]:
            files_on_request.append(r["path"])
        if r["fragments"]:
            fragments[r["path"]] = json.loads(r["fragments"])
    return files, files_on_request, fragments


def _load_amendments(
    conn: sqlite3.Connection, review_id: int, until: int = _NO_LIMIT
) -> dict[int, AmendmentRecord]:
    """Amendments by the stance that presented them, numbered in order. Only what was
    said before round ``until``."""

    # amendment id -> speaker -> (statement id, "support" or "objection"), the last one said.
    said: dict[int, dict[str, tuple[int, str]]] = {}
    for kind, table in (("support", "amendment_support"), ("objection", "amendment_objection")):
        for r in conn.execute(
            f"SELECT x.amendment_id, s.profile_id, s.id AS statement_id FROM {table} x"
            " JOIN statement s ON s.id = x.statement_id WHERE s.review_id = ? AND s.round < ?",
            (review_id, until),
        ):
            by_speaker = said.setdefault(r["amendment_id"], {})
            before = by_speaker.get(r["profile_id"])
            # Later wins; in the same statement an objection wins over a support.
            if before is None or r["statement_id"] >= before[0]:
                by_speaker[r["profile_id"]] = (r["statement_id"], kind)

    amendments_by_stance: dict[int, AmendmentRecord] = {}
    for r in conn.execute(
        "SELECT a.*, s.profile_id, s.id AS statement_id FROM amendment a"
        " JOIN stance st ON st.id = a.stance_id JOIN statement s ON s.id = st.statement_id"
        " WHERE s.review_id = ? AND s.round < ? ORDER BY a.id",
        (review_id, until),
    ):
        amendments_by_stance[r["stance_id"]] = AmendmentRecord(
            id=r["id"],
            number=len(amendments_by_stance) + 1,
            agenda_item_id=r["agenda_item_id"],
            round=r["round"],
            proposer_id=r["profile_id"],
            old_text=r["old_text"],
            new_text=r["new_text"],
            reason=r["reason"],
            effort=r["effort"],
            status=r["status"],
            resolution=r["resolution"],
            **_positions(r["profile_id"], r["statement_id"], said.get(r["id"], {})),
        )
    return amendments_by_stance


def _positions(proposer_id: str, proposed_in: int, said: dict[str, tuple[int, str]]) -> dict:
    """Who supports, objects to and backs an amendment, by the last thing each one said."""
    # Presenting it is the proposer's first support; anything they say later replaces it.
    last = {proposer_id: (proposed_in, "support")}
    for speaker, (statement_id, kind) in said.items():
        if statement_id >= last.get(speaker, (0, ""))[0]:
            last[speaker] = (statement_id, kind)
    order = sorted(last, key=lambda p: last[p][0])
    return {
        "supported_by": [p for p in order if last[p][1] == "support" and p != proposer_id],
        "objected_by": [p for p in order if last[p][1] == "objection"],
        "backed_since": {p: last[p][0] for p in order if last[p][1] == "support"},
    }


def _load_statements(
    conn: sqlite3.Connection,
    review_id: int,
    amendments_by_stance: dict[int, AmendmentRecord],
    until: int = _NO_LIMIT,
) -> list[StatementRecord]:
    """Statements in order, each with its stances, their evidence and amendment."""
    evidence_by_stance: dict[int, list[EvidenceRecord]] = {}
    for r in conn.execute(
        "SELECT e.* FROM evidence e JOIN stance st ON st.id = e.stance_id"
        " JOIN statement s ON s.id = st.statement_id WHERE s.review_id = ? ORDER BY e.id",
        (review_id,),
    ):
        evidence_by_stance.setdefault(r["stance_id"], []).append(
            EvidenceRecord(**{k: r[k] for k in EvidenceRecord.model_fields})
        )

    stances_by_statement: dict[int, list[StanceRecord]] = {}
    on_findings: dict[int, list[StanceRecord]] = {}
    for r in conn.execute(
        "SELECT st.*, f.number AS finding_number FROM stance st"
        " JOIN statement s ON s.id = st.statement_id LEFT JOIN finding f ON f.id = st.finding_id"
        " WHERE s.review_id = ? ORDER BY st.id",
        (review_id,),
    ):
        group = stances_by_statement if r["finding_id"] is None else on_findings
        group.setdefault(r["statement_id"], []).append(
            StanceRecord(
                id=r["id"],
                agenda_item_id=r["agenda_item_id"],
                finding=r["finding_number"],
                stance=r["stance"],
                target=r["target_profile_id"],
                reason=r["reason"],
                risks=json.loads(r["risks"]),
                changed_position=bool(r["changed_position"]),
                convinced_by=r["convinced_by"],
                evidence=evidence_by_stance.get(r["id"], []),
                amendment=amendments_by_stance.get(r["id"]),
                amendment_left_out=bool(r["amendment_left_out"]),
            )
        )

    return [
        StatementRecord(
            id=r["id"],
            round=r["round"],
            turn=r["turn"],
            profile_id=r["profile_id"],
            stances=stances_by_statement.get(r["id"], []),
            findings=on_findings.get(r["id"], []),
        )
        for r in conn.execute(
            "SELECT * FROM statement WHERE review_id = ? AND round < ? ORDER BY round, turn",
            (review_id, until),
        )
    ]


def _load_proposals(
    conn: sqlite3.Connection, review_id: int
) -> tuple[dict[int, str], dict[int, int], dict[int, str]]:
    """The current proposal text of each agenda item, its version and its first text."""
    proposals: dict[int, str] = {}
    versions: dict[int, int] = {}
    originals: dict[int, str] = {}
    for r in conn.execute(
        "SELECT pv.* FROM proposal_version pv JOIN agenda_item a ON a.id = pv.agenda_item_id"
        " WHERE a.review_id = ? ORDER BY pv.agenda_item_id, pv.version",
        (review_id,),
    ):
        proposals[r["agenda_item_id"]] = r["text"]
        versions[r["agenda_item_id"]] = r["version"]
        originals.setdefault(r["agenda_item_id"], r["text"])
    return proposals, versions, originals
