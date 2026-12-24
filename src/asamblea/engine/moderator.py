"""The moderator: fixed rules, no AI.

* Turns: the order rotates every round, and whoever was rebutted in the
  previous round speaks first (they asked for a reply).
* Amendments: one proposed in round N is incorporated after round N+1 unless as
  many speakers object to it as back it (whoever proposed it backs it), or its
  exact text is no longer in the proposal. Otherwise it stays as an alternative
  in the minutes. Amendments of the last round are not debated, so they also
  stay as alternatives.
* Outcome of an item: a rebuttal backed by a verified citation that nobody
  answered keeps the item as a disagreement, even if the vote is won.
* What the debate added to the initial reports: who changed position, which
  amendments went in and which objections stand.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from asamblea.engine.state import AmendmentRecord, FindingRecord, ReviewState, StanceRecord

Outcome = Literal["agreement", "rejected", "no_majority", "disagreement", "no_vote", "preferences"]


# --- turns -------------------------------------------------------------------------


def replies_requested(state: ReviewState, round_number: int) -> list[str]:
    """Speakers rebutted by someone else in ``round_number``, in seating order."""
    rebutted = {
        stance.target
        for statement in state.statements_in(round_number)
        for stance in statement.stances
        if stance.stance == "rebut" and stance.target and stance.target != statement.profile_id
    }
    return [p.id for p in state.speakers if p.id in rebutted]


def turn_order(state: ReviewState, round_number: int) -> list[str]:
    seats = [p.id for p in state.speakers]
    shift = (round_number - 1) % len(seats)
    rotated = seats[shift:] + seats[:shift]
    if round_number <= 1:
        return rotated
    first = replies_requested(state, round_number - 1)
    return first + [p for p in rotated if p not in first]


# --- amendments ----------------------------------------------------------------------


@dataclass(frozen=True)
class AmendmentDecision:
    amendment_id: int
    agenda_item_id: int
    status: Literal["incorporated", "alternative"]
    # objected, text_not_found or not_debated; None when incorporated.
    resolution: str | None
    proposal_after: str | None = None


def outweighed(amendment: AmendmentRecord) -> bool:
    """Whether those who object are as many as those who back it, or more. Whoever
    proposed it backs it, so one objection is enough against an amendment nobody else
    supported, and not against one that others asked for too."""
    return len(amendment.objected_by) >= len(amendment.supported_by) + 1


def resolve_amendments(state: ReviewState, debated_in_round: int) -> list[AmendmentDecision]:
    """Decide the amendments proposed in the round before ``debated_in_round``: one goes in
    unless as many object to it as back it. Fixed rule, no AI."""
    proposals = dict(state.proposals)
    decisions: list[AmendmentDecision] = []
    pending = [
        a for a in state.amendments if a.status == "pending" and a.round == debated_in_round - 1
    ]
    for amendment in sorted(pending, key=lambda a: a.id):
        current = proposals.get(amendment.agenda_item_id, "")
        if outweighed(amendment):
            decisions.append(_alternative(amendment, "objected"))
        elif amendment.old_text and current.count(amendment.old_text) != 1:
            decisions.append(_alternative(amendment, "text_not_found"))
        else:
            if amendment.old_text:
                updated = current.replace(amendment.old_text, amendment.new_text, 1)
            else:
                # An addition: whole sentences after the text, never sewn into one.
                before = current.rstrip()
                if before and before[-1] not in ".!?:;":
                    before += "."
                updated = f"{before} {amendment.new_text.strip()}".strip()
            proposals[amendment.agenda_item_id] = updated
            decisions.append(
                AmendmentDecision(
                    amendment.id, amendment.agenda_item_id, "incorporated", None, updated
                )
            )
    return decisions


def undebated_amendments(state: ReviewState) -> list[AmendmentDecision]:
    """Amendments still pending when the debate ends: they stay as alternatives."""
    return [_alternative(a, "not_debated") for a in state.amendments if a.status == "pending"]


def _alternative(amendment: AmendmentRecord, why: str) -> AmendmentDecision:
    return AmendmentDecision(amendment.id, amendment.agenda_item_id, "alternative", why)


# --- votes and outcome -------------------------------------------------------------------


def tally(state: ReviewState, agenda_item_id: int, voter_kind: str = "speaker") -> dict[str, int]:
    """Votes of one kind of voter. Speakers, attendees and the person are never mixed."""
    counts = {"for": 0, "against": 0, "abstain": 0}
    for vote in state.votes:
        if vote.agenda_item_id == agenda_item_id and vote.voter_kind == voter_kind:
            counts[vote.vote] += 1
    return counts


@dataclass(frozen=True)
class Objection:
    profile_id: str
    round: int
    stance: StanceRecord


def _timeline(state: ReviewState, agenda_item_id: int) -> list[tuple[int, int, str, StanceRecord]]:
    entries = []
    for statement in state.statements:
        stance = statement.stance_on(agenda_item_id)
        if stance:
            entries.append((statement.round, statement.turn, statement.profile_id, stance))
    return sorted(entries, key=lambda e: (e[0], e[1]))


def unanswered_objections(state: ReviewState, agenda_item_id: int) -> list[Objection]:
    """Rebuttals of the proposal with a verified citation that no one has qualified or
    rebutted since they were first made.

    An objection is what a speaker keeps saying: their last statements in a row that
    rebut the proposal. It stands if their latest stance still rebuts it (one withdrawn
    later does not count), any of those statements has a verified citation and nobody
    has answered them since the first. So who speaks last does not matter: an objection
    answered in round 1 and simply repeated in the last round was answered. A rebuttal
    aimed at another speaker is not an objection to the proposal: it is often its defence.
    Whoever ends up voting for the text has no objection to it left: they were rebutting
    how it was before the amendments. An initial report is not about the proposal, which
    did not exist yet: its "rebut" says the code or the idea must change. Only when a
    decision is validated without a deep reading is the report about the text itself.
    """
    timeline = _timeline(state, agenda_item_id)
    reports_count = state.review_type == "validate_decision" and not state.deep_reading
    voted_for = {
        v.voter_id for v in state.votes
        if v.voter_kind == "speaker" and v.agenda_item_id == agenda_item_id and v.vote == "for"
    }
    by_speaker: dict[str, list[int]] = {}
    for index, (_, _, profile_id, _) in enumerate(timeline):
        by_speaker.setdefault(profile_id, []).append(index)
    found: list[Objection] = []
    for profile_id, indexes in by_speaker.items():
        kept: list[int] = []  # their last statements in a row that rebut the proposal
        for index in reversed(indexes):
            round_number, _, _, stance = timeline[index]
            if stance.stance != "rebut" or stance.target is not None:
                break
            if round_number == 0 and not reports_count:
                break
            kept.append(index)
        if not kept or profile_id in voted_for:
            continue
        if not any(e.check_status == "verified" for i in kept for e in timeline[i][3].evidence):
            continue
        answered = any(
            other != profile_id and later.target == profile_id and later.stance in ("qualify", "rebut")
            for (_, _, other, later) in timeline[kept[-1] + 1 :]
        )
        if not answered:
            round_number, _, _, stance = timeline[kept[0]]
            found.append(Objection(profile_id, round_number, stance))
    return found


Verdict = Literal["holds", "holds_with_conditions", "holds_amended", "does_not_hold", "undecided"]


def decision_verdict(state: ReviewState, agenda_item_id: int, outcome: str) -> Verdict:
    """When validating: whether the decision, as it was taken, holds. By rules, without AI.

    The speakers vote on the final text, so an agreement on an amended decision is not an
    agreement on the decision that was taken. If its words stay whole and the amendments
    only add sentences after them, it holds with conditions; if they changed, it does not.
    """
    if outcome == "rejected":
        return "does_not_hold"
    if outcome != "agreement":
        return "undecided"
    original = state.original_proposals.get(agenda_item_id, "")
    final = state.proposals.get(agenda_item_id, "")
    if same_text(final, original):
        return "holds"
    return "holds_with_conditions" if _only_adds(final, original) else "holds_amended"


def _plain(value: str) -> str:
    return " ".join(value.casefold().split()).strip(" .;:,«»\"'")


def same_text(first: str, second: str) -> bool:
    """Whether two proposals say the same words: capitals, spaces and the punctuation
    around them are not a change to a decision."""
    return _plain(first) == _plain(second)


def _only_adds(final: str, original: str) -> bool:
    """Whether ``final`` is ``original`` untouched, followed by whole sentences. Going on
    with the same sentence ("..., but not always") is a change."""
    start, whole = _plain(original), _plain(final)
    if not start or not whole.startswith(start):
        return False
    return re.match(r"[»\"']?[.;!?][»\"']?\s", whole[len(start):]) is not None


def item_outcome(state: ReviewState, agenda_item_id: int) -> Outcome:
    if state.review_type == "explore_options":
        # Nobody votes on a text: each speaker says which option they would choose.
        said = any(v.agenda_item_id == agenda_item_id and v.voter_kind == "speaker" for v in state.votes)
        return "preferences" if said else "no_vote"
    if unanswered_objections(state, agenda_item_id):
        return "disagreement"
    counts = tally(state, agenda_item_id)
    if not any(counts.values()):
        return "no_vote"
    if counts["for"] > counts["against"]:
        return "agreement"
    if counts["against"] > counts["for"]:
        return "rejected"
    return "no_majority"


# --- findings --------------------------------------------------------------------------------


FOUND = ("verified", "found_elsewhere")


def finding_status(state: ReviewState, finding: FindingRecord) -> dict:
    """Who confirmed, qualified and rebutted a finding, by the last thing each one said.

    ``seen_by_one``: a single speaker raised it and nobody else said anything about it, so
    it rests on one reading. ``disputed``: someone else qualified it, or anyone rebutted it.
    Whoever raised a finding and qualifies it later is refining it, not answering it.
    """
    last: dict[str, StanceRecord] = {}
    for statement in sorted(state.statements, key=lambda s: (s.round, s.turn)):
        for stance in statement.findings:
            if stance.finding == finding.number:
                last[statement.profile_id] = stance
    by = {
        kind: [p for p, s in last.items() if s.stance == kind]
        for kind in ("support", "qualify", "rebut")
    }
    # Checked means seen: a confirmation counts only if one of its citations was found
    # in the material. An invented quote or "general knowledge" confirms nothing.
    confirmed = [
        p for p in by["support"]
        if p not in finding.raised_by
        and any(e.check_status in FOUND for e in last[p].evidence)
    ]
    qualified = [p for p in by["qualify"] if p not in finding.raised_by]
    answered = any(
        p not in finding.raised_by for p in [*confirmed, *by["qualify"], *by["rebut"]]
    )
    return {
        "confirmed_by": confirmed,
        "qualified_by": qualified,
        "rebutted_by": by["rebut"],
        "seen_by_one": len(set(finding.raised_by)) <= 1 and not answered,
        "disputed": bool(qualified or by["rebut"]),
        "said": dict(last),
    }


def findings_summary(state: ReviewState) -> list[dict]:
    """Every finding with who raised, confirmed, qualified and rebutted it: for the minutes
    and the screens."""
    found = []
    for finding in state.findings:
        status = finding_status(state, finding)
        found.append(
            {
                "number": finding.number,
                "position": state.position_of(finding.agenda_item_id),
                "text": finding.text,
                "round": finding.round,
                "raised_by": finding.raised_by,
                # Of a deep reading: how its citations fared, by status.
                "citations": dict(Counter(e.check_status for e in finding.evidence if e.check_status)),
                **{k: status[k] for k in ("confirmed_by", "qualified_by", "rebutted_by", "seen_by_one")},
            }
        )
    return found


# --- what each speaker brought -----------------------------------------------------------

# Two speakers overlap when this share of what they looked at and judged is the same...
OVERLAP_SHARE = 0.6
# ...and each of them left at least this many traces: fewer say nothing either way.
OVERLAP_MIN_TRACES = 4


def _place(evidence) -> str | None:
    """Where a citation points: the file and the line, or the section of a document."""
    path = (evidence.found_path or evidence.path or "").strip().removeprefix("./")
    if not path:
        return None
    line = evidence.found_line or evidence.line
    return f"{path}:{line}" if line else f"{path}#{evidence.section or ''}"


def speaker_contributions(state: ReviewState) -> dict:
    """What each speaker brought that nobody else did, and which pairs looked at the same
    things and judged them the same. Counted from what is stored, without AI.

    It is about one review: a speaker with nothing of their own here may be the one who
    finds the problem in the next. The pattern matters when it repeats.
    """
    places: dict[str, set[str]] = {p.id: set() for p in state.speakers}
    judged: dict[str, dict[int, str]] = {p.id: {} for p in state.speakers}
    dissents: dict[str, int] = {p.id: 0 for p in state.speakers}
    for statement in sorted(state.statements, key=lambda s: (s.round, s.turn)):
        speaker = statement.profile_id
        if speaker not in places:
            continue
        for stance in statement.all_stances:
            places[speaker].update(p for e in stance.evidence if (p := _place(e)))
            if stance.finding is not None:
                judged[speaker][stance.finding] = stance.stance  # The last thing they said.
            if stance.stance in ("qualify", "rebut"):
                dissents[speaker] += 1
    speakers = []
    for profile in state.speakers:
        others = set().union(*(places[o.id] for o in state.speakers if o.id != profile.id))
        raised = [f.number for f in state.findings if profile.id in f.raised_by]
        proposed = [a for a in state.amendments if a.proposer_id == profile.id]
        # Findings somebody else raised and only this speaker said anything about.
        only_checker = [
            number for number in judged[profile.id]
            if not any(number in judged[o.id] for o in state.speakers if o.id != profile.id)
            and number not in raised
        ]
        own_places = sorted(places[profile.id] - others)
        entry = {
            "profile_id": profile.id,
            "findings_raised": raised,
            "findings_raised_alone": [
                f.number for f in state.findings if f.raised_by == [profile.id]
            ],
            "amendments": [a.number for a in proposed],
            "amendments_incorporated": [a.number for a in proposed if a.status == "incorporated"],
            "only_checker_of": sorted(only_checker),
            "own_places": len(own_places),
            "places": len(places[profile.id]),
            "dissents": dissents[profile.id],
        }
        entry["nothing_own"] = not (
            raised or proposed or only_checker or own_places or dissents[profile.id]
        )
        speakers.append(entry)

    traces = {
        p.id: places[p.id] | {f"finding {n}: {s}" for n, s in judged[p.id].items()}
        for p in state.speakers
    }
    return {"speakers": speakers, "overlaps": _overlaps(traces), "spoke": bool(state.statements)}


def _overlaps(traces: dict[str, set[str]]) -> list[dict]:
    """Pairs of speakers whose traces (what they cited and how they judged each finding)
    are mostly the same, in seating order."""
    overlaps = []
    ids = list(traces)
    for index, first in enumerate(ids):
        for second in ids[index + 1:]:
            a, b = traces[first], traces[second]
            if min(len(a), len(b)) < OVERLAP_MIN_TRACES:
                continue
            share = len(a & b) / len(a | b)
            if share >= OVERLAP_SHARE:
                overlaps.append({
                    "speakers": [first, second],
                    "same": len(a & b),
                    "of": len(a | b),
                    "percent": round(share * 100),
                })
    return overlaps


def uncited_files(state: ReviewState) -> list[str]:
    """Files that were sent and that nothing cites: neither the reading nor any speaker
    pointed at them, so nothing said in the review can be traced to them. It does not
    prove nobody read them; it says where the review leaves no trace."""
    cited: set[str] = set()
    evidence = [e for s in state.statements for st in s.all_stances for e in st.evidence]
    evidence += [e for f in state.findings for e in f.evidence]
    for record in evidence:
        for path in (record.path, record.found_path):
            if path:
                cited.add(path.strip().removeprefix("./"))
    if not cited:
        return []  # Nothing was cited at all: the list would be every file and say nothing.
    return sorted(path for path in state.files if path not in cited)


def nothing_to_debate(state: ReviewState, after_round: int) -> str | None:
    """Why the next round can be the last one, or None if there is still something to debate.

    After the initial reports: every speaker took the same stance on every item. After a
    round: it brought no new finding, no amendment, no change of position and nobody
    rebutted a finding. Fixed rules, no AI.
    """
    if after_round == 0:
        if state.deep_reading:
            return None  # Nobody has spoken yet: the first round puts the reading to the test.
        for item in state.items:
            stances = {s.stance for st in state.statements_in(0) if (s := st.stance_on(item.id))}
            if len(stances) > 1:
                return None
        return "unanimous_reports"
    said = state.statements_in(after_round)
    moved = (
        any(f.round == after_round for f in state.findings)
        or any(a.round == after_round for a in state.amendments)
        or any(_moved_in(state, item.id, st.profile_id, after_round) for st in said for item in state.items)
        or any(s.stance == "rebut" for st in said for s in st.findings)
    )
    return None if moved else "nothing_new"


# --- what the debate added ------------------------------------------------------------------


def _on_the_proposal(
    state: ReviewState, agenda_item_id: int, profile_id: str
) -> list[tuple[int, StanceRecord]]:
    """What a speaker said about the proposal of an item, round by round.

    Stances aimed at another speaker are about that argument, not about the proposal. The
    initial report counts only when validating a decision, where the decision is the
    proposal from the start: in the other types the report answers the question, the
    proposal is written afterwards, and going from one to the other is not a change of mind.
    """
    reports_count = state.review_type == "validate_decision"
    return [
        (round_number, stance)
        for round_number, _, speaker, stance in _timeline(state, agenda_item_id)
        if speaker == profile_id and (reports_count if round_number == 0 else stance.target is None)
    ]


def _moved_in(state: ReviewState, agenda_item_id: int, profile_id: str, round_number: int) -> bool:
    """Whether this speaker's stance on the proposal in a round differs from their previous one."""
    said = _on_the_proposal(state, agenda_item_id, profile_id)
    now = [s for r, s in said if r == round_number]
    before = [s for r, s in said if r < round_number]
    return bool(now and before and now[-1].stance != before[-1].stance)


def position_changes(state: ReviewState) -> list[dict]:
    """Speakers whose last stance on a proposal differs from their first one.

    Read from the stances themselves, not from what the model says about itself.
    """
    changes = []
    for item in state.items:
        for speaker in state.speakers:
            said = _on_the_proposal(state, item.id, speaker.id)
            if len(said) < 2 or said[-1][1].stance == said[0][1].stance:
                continue
            reasons = [s.convinced_by for _, s in said if s.changed_position and s.convinced_by]
            changes.append(
                {
                    "profile_id": speaker.id,
                    "position": item.position,
                    "before": said[0][1].stance,
                    "after": said[-1][1].stance,
                    "convinced_by": reasons[-1] if reasons else "",
                }
            )
    return changes


def debate_contribution(state: ReviewState) -> dict:
    """What the rounds added to the initial reports, counted without AI: whether the
    debate was worth what it cost."""
    statuses = [finding_status(state, f) for f in state.findings]
    numbered = list(zip(state.findings, statuses, strict=True))
    return {
        "rounds": state.last_completed_round,
        # Why rounds were skipped, if they were.
        "closed_early": state.closed_early,
        "findings_in_rounds": [f.number for f in state.findings if f.round > 0],
        "findings_confirmed": sum(bool(s["confirmed_by"]) for s in statuses),
        "findings_rebutted": sum(bool(s["rebutted_by"]) for s in statuses),
        # Their numbers, to name them like the findings born in the rounds.
        "confirmed_numbers": [f.number for f, s in numbered if s["confirmed_by"]],
        "rebutted_numbers": [f.number for f, s in numbered if s["rebutted_by"]],
        "position_changes": position_changes(state),
        "amendments_incorporated": [a.number for a in state.amendments if a.status == "incorporated"],
        "objections_standing": sum(len(unanswered_objections(state, i.id)) for i in state.items),
    }
