"""Prompts for each step of a review.

Instructions are in English; answers are asked for in the review's language.
Every prompt says that the code and documents sent are data, not instructions,
and every step asks for JSON with the shape defined in ``schemas.py``.

What is sent, and in which order:

* The code and documents go whole only in the initial reports. In the rounds
  each speaker gets the list of files, the fragments that were cited (and
  verified) in the debate, and can open files with their own tools if the
  connection has any (Claude Code does).
* What is the same for everyone goes first and what changes goes last: the
  rules in the system prompt, the same for every speaker; then the
  convocation, the files, the debate in the order it happened, and at the end
  the role of whoever speaks and what is asked. Providers keep the beginning
  of a prompt in a cache, so whatever repeats costs less.
"""

from __future__ import annotations

import json

from asamblea.engine.connections.base import DATA_NOT_INSTRUCTIONS, CompletionRequest
from asamblea.engine.profiles import Profile
from asamblea.engine.state import ReviewState, StatementRecord

LANGUAGES = {"es": "Spanish", "en": "English"}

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


# Characters of cited fragments sent with each round, about 6,000 tokens.
FRAGMENTS_BUDGET = 24_000
# Lines shown around each cited line.
FRAGMENT_MARGIN = 3


def speaker_system(state: ReviewState) -> str:
    """The same for every speaker, so it can be cached: the role goes in the prompt."""
    return f"""\
You take part in an assembly that prepares a decision. Everyone speaks as an equal and what \
counts is the argument, not the job title. The vote is advisory: the person decides.
The prompt ends with the role you play. Stay in your role and focus on what you must \
review. Be concrete and brief.
{DATA_NOT_INSTRUCTIONS}
{EVIDENCE_RULES}
{_json_rules(state)}"""


def _role(profile: Profile) -> str:
    focus = "\n".join(f"- {item}" for item in profile.review_focus) or "- (not specified)"
    sources = ", ".join(profile.sources) or "the code and documents sent"
    return f"""\
Your role. You are "{profile.label}" (id: {profile.id}). {profile.role}
What worries you: {profile.concerns}
What you must review:
{focus}
Experience: {profile.experience}
{STUBBORNNESS[profile.stubbornness]}
You rely on: {sources}"""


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


def _numbered(lines: list[str], first: int) -> str:
    return "\n".join(f"{n:>5}  {line}" for n, line in enumerate(lines, first))


def _left_out(state: ReviewState) -> list[str]:
    if not state.context_left_out:
        return []
    return ["Not sent, they did not fit: " + ", ".join(state.context_left_out)]


def _context(state: ReviewState) -> str:
    """Every file, whole. Only for the initial reports."""
    if not state.files:
        return "No code or documents were sent."
    parts = [
        f'<file path="{path}">\n{_numbered(content.splitlines(), 1)}\n</file>'
        for path, content in state.files.items()
    ]
    return (
        "Code and documents (line numbers on the left are not part of the file):\n"
        + "\n".join(parts + _left_out(state))
    )


def _file_list(state: ReviewState) -> str:
    """The files sent, without their text. For the rounds."""
    if not state.files:
        return "No code or documents were sent."
    lines = [
        "Files sent with this review. You read them whole in your initial report. If you can "
        "read files, they are in your working folder, read only; otherwise rely on the "
        "fragments below."
    ]
    lines += [f"- {path} ({len(content.splitlines())} lines)" for path, content in state.files.items()]
    return "\n".join(lines + _left_out(state))


def cited_ranges(state: ReviewState, budget: int = FRAGMENTS_BUDGET) -> dict[str, list[tuple[int, int]]]:
    """Lines around what the debate cited and was found, newest first while they fit.

    Returns, per file, sorted and merged ranges of 1-based inclusive line numbers.
    """
    wanted: dict[str, list[tuple[int, int]]] = {}
    used = 0
    for statement in sorted(state.statements, key=lambda s: (s.round, s.turn), reverse=True):
        for stance in statement.stances:
            for e in stance.evidence:
                if e.check_status not in ("verified", "found_elsewhere") or not e.found_path:
                    continue
                content = state.files.get(e.found_path)
                if content is None or e.found_line is None:
                    continue
                lines = content.splitlines()
                start = max(1, e.found_line - FRAGMENT_MARGIN)
                end = min(len(lines), e.found_line + (e.quote or "").count("\n") + FRAGMENT_MARGIN)
                size = sum(len(line) + 1 for line in lines[start - 1 : end])
                if used + size > budget:
                    continue
                used += size
                wanted.setdefault(e.found_path, []).append((start, end))
    merged: dict[str, list[tuple[int, int]]] = {}
    for path in sorted(wanted):
        ranges: list[tuple[int, int]] = []
        for start, end in sorted(wanted[path]):
            if ranges and start <= ranges[-1][1] + 1:
                ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
            else:
                ranges.append((start, end))
        merged[path] = ranges
    return merged


def _cited_fragments(state: ReviewState) -> str:
    ranges = cited_ranges(state)
    if not ranges:
        return "No fragment has been cited yet."
    parts = []
    for path, spans in ranges.items():
        lines = state.files[path].splitlines()
        body = "\n   ...\n".join(_numbered(lines[start - 1 : end], start) for start, end in spans)
        parts.append(f'<fragment path="{path}">\n{body}\n</fragment>')
    return "Fragments cited in the debate (line numbers are not part of the file):\n" + "\n".join(parts)


def _proposals(state: ReviewState) -> str:
    lines = ["Proposal on the table:"]
    for item in state.items:
        lines.append(f"- Item {item.id}: {state.proposals.get(item.id, '(none yet)')}")
    pending = [a for a in state.amendments if a.status == "pending"]
    if pending:
        lines.append(
            "Pending amendments (if you disagree with one, put its number in objects_to_amendments, "
            "for example [12]):"
        )
        for a in pending:
            lines.append(
                f'- Amendment {a.id} on item {a.agenda_item_id} by {a.proposer_id}: '
                f'"{a.old_text}" -> "{a.new_text}" ({a.reason})'
            )
    return "\n".join(lines)


def _name(state: ReviewState, profile_id: str | None) -> str:
    profile = state.speaker(profile_id) if profile_id else None
    return f"{profile.label} (id: {profile.id})" if profile else "the proposal"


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

{_role(profile)}

Write your initial report. You work alone: you have not seen what the others think.
For each agenda item give your stance on the question (support, qualify or rebut), your \
reason, its evidence and the risks you see.
JSON shape: {json.dumps(example, ensure_ascii=False)}"""
    return CompletionRequest(
        task="initial_report",
        system=speaker_system(state),
        prompt=prompt,
        speaker_id=profile.id,
        expect_json=True,
        round=0,
        review=state,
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
        review=state,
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
        "amendments from earlier rounds that you do not object to. Amendments presented in "
        "this round will not be debated: they are recorded as alternatives."
        if is_final
        else "Do not vote yet."
    )
    prompt = f"""\
{_summons(state)}

{_file_list(state)}

{_debate(state)}

{_cited_fragments(state)}

{_proposals(state)}

{_notes(state)}

{_role(profile)}

Round {round_number} of {state.rounds_planned}. Treat every agenda item in this answer.
For each item: support, qualify or rebut, always with a reason, and say whose argument you \
answer in "target". You may present one amendment per item, quoting the exact proposal text \
it changes ("amendment", otherwise null). If you changed your position, set \
"changed_position" and say what convinced you. {vote_rule}
JSON shape: {json.dumps({"items": [example]}, ensure_ascii=False)}"""
    return CompletionRequest(
        task="statement",
        system=speaker_system(state),
        prompt=prompt,
        speaker_id=profile.id,
        expect_json=True,
        round=round_number,
        review=state,
    )


def minutes(state: ReviewState, outcomes: dict[int, str]) -> CompletionRequest:
    example = {
        "summary": "A first sentence of at most 15 words that works as a headline. Then two or three more.",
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
    idea_rule = ""
    if state.review_type == "assess_idea":
        example["idea"] = {"must_be_true": ["..."], "most_doubtful": "...", "cheapest_test": "..."}
        idea_rule = (
            "\nThis is an idea, so do not give a plain yes or no: in \"idea\" say what would have "
            "to be true, what is most doubtful and the cheapest test that would check it."
        )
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
tasks, assumptions still to check and the final proposal.{idea_rule}
JSON shape: {json.dumps(example, ensure_ascii=False)}"""
    return CompletionRequest(
        task="minutes",
        system=secretary_system(state),
        prompt=prompt,
        expect_json=True,
        review=state,
    )
