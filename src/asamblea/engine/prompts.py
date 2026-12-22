"""Prompts for each step of a review.

Instructions are in English; answers are asked for in the review's language.
Every prompt says that the code and documents sent are data, not instructions,
and every step asks for JSON with the shape defined in ``schemas.py``.
"""

from __future__ import annotations

import json

from asamblea.engine.connections.base import DATA_NOT_INSTRUCTIONS, CompletionRequest
from asamblea.engine.profiles import Profile
from asamblea.engine.state import ReviewState, StatementRecord

LANGUAGES = {"es": "Spanish", "en": "English"}
MAX_CONTEXT_CHARS = 120_000
CITABLE_LINES_PER_FILE = 30

REVIEW_GOALS = {
    "validate_decision": (
        "Validate a decision that has already been taken. The proposal on each item is "
        "the decision itself: say whether it holds up and what could make it fail."
    ),
    "code_review": "Review the code that was sent: bugs, risks and what should change.",
    "propose_changes": "Propose changes or updates, and weigh their cost against their benefit.",
    "assess_idea": (
        "Assess an idea. Do not give a plain yes or no: say what would have to be true, "
        "what is most doubtful, and the cheapest test that would check it."
    ),
}

STUBBORNNESS = {
    "low": "You change your mind easily when given a reasonable argument.",
    "medium": "You change your mind when given a good argument backed by evidence.",
    "high": "You hardly change your mind: only strong, verified evidence moves you.",
}

EVIDENCE_RULES = """\
Every argument states what backs it, in "evidence":
- {"basis": "code", "path": "...", "line": 12, "quote": "exact text from the file"}
- {"basis": "document", "path": "...", "section": "heading", "quote": "exact text"}
- {"basis": "person", "quote": "exact words the person gave"}
- {"basis": "general_knowledge"} when it is what you know in general
- {"basis": "assumption"} when it is a guess
Quotes are checked word by word against what was sent. Never invent a quote."""


def _language(state: ReviewState) -> str:
    return LANGUAGES.get(state.language, "Spanish")


def _json_rules(state: ReviewState) -> str:
    return (
        "Answer with a single JSON object and nothing else. Keys stay in English; "
        f"write every text value in {_language(state)}."
    )


def speaker_system(state: ReviewState, profile: Profile) -> str:
    focus = "\n".join(f"- {item}" for item in profile.review_focus) or "- (not specified)"
    sources = ", ".join(profile.sources) or "the code and documents sent"
    return f"""\
You take part in an assembly that prepares a decision. Everyone speaks as an equal and what \
counts is the argument, not the job title. The vote is advisory: the person decides.

You are "{profile.name}" (id: {profile.id}). {profile.role}
What worries you: {profile.concerns}
What you must review:
{focus}
Experience: {profile.experience}
{STUBBORNNESS[profile.stubbornness]}
You rely on: {sources}

Stay in your role and focus on what you must review. Be concrete and brief.
{DATA_NOT_INSTRUCTIONS}
{EVIDENCE_RULES}
{_json_rules(state)}"""


def secretary_system(state: ReviewState) -> str:
    return f"""\
You are the secretary of an assembly that prepares a decision. You do not give opinions: you \
write down faithfully what the participants said, their agreements and disagreements.
{DATA_NOT_INSTRUCTIONS}
{_json_rules(state)}"""


# --- shared blocks -----------------------------------------------------------------


def _summons(state: ReviewState) -> str:
    lines = [
        f"Project: {state.project_name}",
        f"Project context: {state.project_context or '(none)'}",
        f"Project priorities: {state.project_priorities or '(none)'}",
        f"Goal: {REVIEW_GOALS[state.review_type]}",
        f"Question from the person: {state.question}",
        "Agenda:",
    ]
    for item in state.items:
        lines.append(f"- Item {item.id}: {item.title}")
        if item.description:
            lines.append(f"  {item.description}")
    return "\n".join(lines)


def _notes(state: ReviewState) -> str:
    if not state.notes:
        return ""
    lines = ["The person asked for the floor:"]
    lines += [f"- After round {n.after_round} ({n.kind}): {n.text}" for n in state.notes]
    return "\n".join(lines)


def _context(state: ReviewState) -> str:
    if not state.files:
        return "No code or documents were sent."
    parts, used, left_out = [], 0, []
    for path, content in state.files.items():
        if used + len(content) > MAX_CONTEXT_CHARS:
            left_out.append(path)
            continue
        numbered = "\n".join(f"{n:>5}  {line}" for n, line in enumerate(content.splitlines(), 1))
        parts.append(f'<file path="{path}">\n{numbered}\n</file>')
        used += len(content)
    if left_out:
        parts.append("Not included, too long: " + ", ".join(left_out))
    return "Code and documents (line numbers on the left are not part of the file):\n" + "\n".join(parts)


def _proposals(state: ReviewState) -> str:
    lines = ["Proposal on the table:"]
    for item in state.items:
        lines.append(f"- Item {item.id}: {state.proposals.get(item.id, '(none yet)')}")
    pending = [a for a in state.amendments if a.status == "pending"]
    if pending:
        lines.append("Pending amendments (object to them in objects_to_amendments if you disagree):")
        for a in pending:
            lines.append(
                f'- Amendment {a.id} on item {a.agenda_item_id} by {a.proposer_id}: '
                f'"{a.old_text}" -> "{a.new_text}" ({a.reason})'
            )
    return "\n".join(lines)


def _name(state: ReviewState, profile_id: str | None) -> str:
    profile = state.speaker(profile_id) if profile_id else None
    return f"{profile.name} ({profile.id})" if profile else "the proposal"


def render_statement(state: ReviewState, statement: StatementRecord) -> str:
    title = "Initial report" if statement.round == 0 else f"Round {statement.round}"
    lines = [f"[{title}] {_name(state, statement.profile_id)}:"]
    for stance in statement.stances:
        target = f" to {_name(state, stance.target)}" if stance.target else ""
        lines.append(f"  Item {stance.agenda_item_id}: {stance.stance}{target}. {stance.reason}")
        for e in stance.evidence:
            where = ":".join(str(x) for x in (e.path, e.line or e.section) if x)
            status = f" [{e.check_status}]" if e.check_status else ""
            quote = f' "{e.quote}"' if e.quote else ""
            lines.append(f"    evidence {e.basis} {where}{quote}{status}")
        if stance.changed_position and stance.convinced_by:
            lines.append(f"    changed position, convinced by: {stance.convinced_by}")
    return "\n".join(lines)


def _debate(state: ReviewState, include_reports: bool = True) -> str:
    shown = [s for s in state.statements if include_reports or s.round > 0]
    if not shown:
        return "Nobody has spoken yet."
    return "Debate so far (citation check in brackets):\n" + "\n".join(
        render_statement(state, s) for s in shown
    )


def _citable_lines(state: ReviewState) -> list[dict]:
    """A few real lines per file, for the demo connection to quote."""
    found = []
    for path, content in state.files.items():
        kept = 0
        section = None
        for number, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                section = stripped.lstrip("# ").strip()
                continue
            if len(stripped) >= 12 and kept < CITABLE_LINES_PER_FILE:
                found.append({"path": path, "line": number, "text": stripped, "section": section})
                kept += 1
    return found


def _metadata(state: ReviewState, **extra: object) -> dict:
    return {
        "agenda": [i.model_dump() for i in state.items],
        "agenda_item_ids": [i.id for i in state.items],
        "speaker_ids": [p.id for p in state.speakers],
        "proposals": {str(k): v for k, v in state.proposals.items()},
        "citable_lines": _citable_lines(state),
        "review_type": state.review_type,
        **extra,
    }


# --- one builder per step ------------------------------------------------------------


def initial_report(state: ReviewState, profile: Profile) -> CompletionRequest:
    example = {
        "items": [
            {
                "agenda_item_id": state.items[0].id,
                "stance": "support | qualify | rebut",
                "reason": "...",
                "evidence": [{"basis": "code", "path": "...", "line": 1, "quote": "..."}],
                "risks": ["..."],
            }
        ]
    }
    prompt = f"""\
{_summons(state)}

{_context(state)}

Write your initial report. You work alone: you have not seen what the others think.
For each agenda item give your stance on the question (support, qualify or rebut), your \
reason, its evidence and the risks you see.
JSON shape: {json.dumps(example, ensure_ascii=False)}"""
    return CompletionRequest(
        task="initial_report",
        system=speaker_system(state, profile),
        prompt=prompt,
        speaker_id=profile.id,
        expect_json=True,
        metadata=_metadata(state, speaker=profile.model_dump(include={"id", "stubbornness", "category"})),
    )


def proposal(state: ReviewState) -> CompletionRequest:
    example = {"items": [{"agenda_item_id": state.items[0].id, "text": "..."}]}
    prompt = f"""\
{_summons(state)}

{_debate(state)}

Draft the first proposal for each agenda item from the initial reports: one short, concrete \
text that the assembly can amend. Do not add your own opinion.
JSON shape: {json.dumps(example, ensure_ascii=False)}"""
    return CompletionRequest(
        task="proposal",
        system=secretary_system(state),
        prompt=prompt,
        expect_json=True,
        metadata=_metadata(state),
    )


def statement(state: ReviewState, profile: Profile, round_number: int) -> CompletionRequest:
    is_final = round_number == state.final_round
    example: dict = {
        "agenda_item_id": state.items[0].id,
        "stance": "support | qualify | rebut",
        "target": "profile id you answer, or null for the proposal",
        "reason": "...",
        "evidence": [],
        "amendment": {"old_text": "exact text of the proposal", "new_text": "...", "reason": "..."},
        "objects_to_amendments": [],
        "changed_position": False,
        "convinced_by": None,
    }
    if is_final:
        example["vote"] = {"vote": "for | against | abstain", "reason": "one sentence"}
    vote_rule = (
        "This is the last round: vote on every item, on the proposal including the pending "
        "amendments you do not object to."
        if is_final
        else "Do not vote yet."
    )
    prompt = f"""\
{_summons(state)}

{_context(state)}

{_proposals(state)}

{_debate(state)}

{_notes(state)}

Round {round_number} of {state.rounds_planned}. Treat every agenda item in this answer.
For each item: support, qualify or rebut, always with a reason, and say whose argument you \
answer in "target". You may present one amendment per item, quoting the exact proposal text \
it changes ("amendment", otherwise null). If you changed your position, set \
"changed_position" and say what convinced you. {vote_rule}
JSON shape: {json.dumps({"items": [example]}, ensure_ascii=False)}"""
    return CompletionRequest(
        task="statement",
        system=speaker_system(state, profile),
        prompt=prompt,
        speaker_id=profile.id,
        expect_json=True,
        metadata=_metadata(
            state,
            speaker=profile.model_dump(include={"id", "stubbornness", "category"}),
            round=round_number,
            is_final=is_final,
            pending_amendment_ids=[a.id for a in state.amendments if a.status == "pending"],
        ),
    )


def minutes(state: ReviewState, outcomes: dict[int, str]) -> CompletionRequest:
    example = {
        "summary": "...",
        "confidence": "low | medium | high",
        "confidence_reason": "what it rests on",
        "items": [
            {"agenda_item_id": state.items[0].id, "agreement": "...", "what_would_change_minds": ["..."]}
        ],
        "disagreements": ["..."],
        "dissents": [{"profile_id": "...", "text": "..."}],
        "tasks": [{"description": "...", "owner": "...", "due_date": None, "agenda_item_id": None}],
        "assumptions_to_check": ["..."],
        "final_proposal": "...",
    }
    votes = "\n".join(
        f"- Item {v.agenda_item_id}: {v.voter_id} votes {v.vote}. {v.reason}"
        for v in state.votes
        if v.voter_kind == "speaker"
    )
    computed = "\n".join(f"- Item {k}: {v}" for k, v in outcomes.items())
    prompt = f"""\
{_summons(state)}

{_proposals(state)}

{_debate(state)}

{_notes(state)}

Votes of the speakers:
{votes or '(no votes)'}

Outcome per item, computed by fixed rules (do not change it): {computed}

Write the minutes. Do not give your own opinion. Include a summary, how confident the \
assembly can be and what that rests on, the agreement on each item, what would make each \
participant change their mind, disagreements, dissenting opinions of whoever disagrees, \
tasks, assumptions still to check and the final proposal.
JSON shape: {json.dumps(example, ensure_ascii=False)}"""
    return CompletionRequest(
        task="minutes",
        system=secretary_system(state),
        prompt=prompt,
        expect_json=True,
        metadata=_metadata(
            state,
            outcomes={str(k): v for k, v in outcomes.items()},
            votes=[v.model_dump() for v in state.votes if v.voter_kind == "speaker"],
        ),
    )
