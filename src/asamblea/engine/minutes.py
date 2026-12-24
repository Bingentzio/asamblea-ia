"""Minutes: the draft, the person's decision and the approval.

The secretary's answer (``MinutesDraft``) is combined with what the engine
computed without AI (votes, outcome per item, objections, amendments, citation
checks) into a payload, and rendered as Markdown in ADR form.

The draft is regenerated when the person votes or decides, until they edit the
text by hand. Approved minutes never change; the database enforces it too.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date
from typing import Literal

from asamblea.engine import effort, moderator
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound
from asamblea.engine.schemas import MinutesDraft, MinutesItem, TaskInput
from asamblea.engine.spending import Spending, review_spending
from asamblea.engine.state import ReviewState, load_review
from asamblea.texts import text

Decision = Literal["accepted", "rejected", "pending"]


class MinutesStateError(RuntimeError):
    pass


# --- payload: what the minutes say, as data ------------------------------------------------


def build_payload(state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]) -> dict:
    # The secretary names items by their number on the agenda.
    by_item = {agenda.id: i for i in draft.items if (agenda := state.item_at(i.item))}
    items = []
    for item in state.items:
        objections = moderator.unanswered_objections(state, item.id)
        secretary = by_item.get(item.id)
        outcome = outcomes.get(item.id, moderator.item_outcome(state, item.id))
        # A verdict comes from the vote: a reading nobody debated has none.
        validating = state.review_type == "validate_decision" and bool(state.statements)
        items.append(
            {
                "id": item.id,
                "position": item.position,
                "title": item.title,
                "final_proposal": state.proposals.get(item.id, ""),
                "outcome": outcome,
                # Only when validating: the decision as it was taken, and whether it holds.
                "verdict": moderator.decision_verdict(state, item.id, outcome) if validating else None,
                "original_proposal": state.original_proposals.get(item.id, ""),
                "agreement": secretary.agreement if secretary else "",
                "answer": secretary.answer if secretary else "",
                "what_would_change_minds": secretary.what_would_change_minds if secretary else [],
                "fails_if_unchanged": secretary.fails_if_unchanged if secretary and validating else [],
                "speaker_votes": moderator.tally(state, item.id, "speaker"),
                "not_voted": _not_voted(state, item.id),
                "votes": [
                    {**v.model_dump(), "preferred": _preferred_alternatives(state, item.id, v.voter_id)}
                    for v in state.votes
                    if v.agenda_item_id == item.id and v.voter_kind == "speaker"
                ],
                "objections": [
                    {"profile_id": o.profile_id, "round": o.round, "reason": o.stance.reason}
                    for o in objections
                ],
                "incorporated": [
                    a.model_dump() for a in state.amendments
                    if a.agenda_item_id == item.id and a.status == "incorporated"
                ],
                "alternatives": [
                    a.model_dump() for a in state.amendments
                    if a.agenda_item_id == item.id and a.status == "alternative"
                ],
            }
        )
    evidence = [e for s in state.statements for st in s.all_stances for e in st.evidence]
    evidence += [e for f in state.findings for e in f.evidence]  # The deep reading's citations.
    return {
        "secretary": draft.model_dump(),
        "items": items,
        "evidence_basis": dict(Counter(e.basis for e in evidence)),
        "citation_status": dict(Counter(e.check_status for e in evidence if e.check_status)),
        "findings": moderator.findings_summary(state),
        "contribution": moderator.debate_contribution(state),
        # The deep reading the review started with, and whether nobody debated it.
        "reading": state.reading,
        "read_only": bool(state.reading) and not state.statements,
        # The hours of the plan and the amendments, added up, against those available.
        "effort": effort.summary(state),
        # What each speaker brought of their own, and who looked at the same things.
        "speakers_contribution": moderator.speaker_contributions(state),
        # Files sent that nothing cites: where the review leaves no trace.
        "uncited_files": moderator.uncited_files(state),
        "speakers": {p.id: p.label for p in state.speakers},
        "files_sent": len(state.files),
        # Ticked by the person and not sent because they did not fit: nobody read them.
        "files_left_out": list(state.context_left_out),
        "files_on_request": len(state.files_on_request),
        "code_commits": state.code_commits,
    }


def _preferred_alternatives(state: ReviewState, agenda_item_id: int, voter_id: str) -> list[int]:
    """Amendments left out of the final text that the voter still backed at the end.

    A vote is on the final text; this shows when the voter wanted another one. Backing an
    amendment that went in later, or objecting to this one, means they changed their mind.
    """
    on_item = [a for a in state.amendments if a.agenda_item_id == agenda_item_id]
    backed_winner = max(
        (a.backed_since.get(voter_id, -1) for a in on_item if a.status == "incorporated"), default=-1
    )
    return [
        a.number for a in on_item
        if a.status == "alternative" and a.backed_since.get(voter_id, -1) > backed_winner
    ]


def save_draft(
    conn: sqlite3.Connection, state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]
) -> None:
    """Store the draft and its tasks. Must run inside the caller's transaction."""
    payload = build_payload(state, draft, outcomes)
    # Every call is logged before the minutes are saved, the secretary's included.
    spending = review_spending(conn, state.id)
    payload["is_demo"] = spending.is_demo
    payload["spending"] = spending.model_dump()
    markdown = render_markdown(state, payload, decision="pending", decision_reason="")
    conn.execute(
        "INSERT INTO minutes (review_id, payload, markdown, created_at) VALUES (?, ?, ?, ?)",
        (state.id, json.dumps(payload, ensure_ascii=False), markdown, utc_now()),
    )
    for task in draft.tasks:
        agenda = state.item_at(task.item) if task.item is not None else None
        conn.execute(
            "INSERT INTO task (review_id, agenda_item_id, description, owner, due_date, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                state.id,
                agenda.id if agenda else None,
                task.description,
                task.owner,
                task.due_date,
                utc_now(),
            ),
        )


def draft_from_reading(state: ReviewState) -> MinutesDraft:
    """The minutes of a deep reading that did not go to the assembly: what the reading
    said, as it said it. No AI: nothing is rewritten."""
    read = state.reading or {}
    verdicts = {v["item"]: v.get("verdict", "") for v in read.get("verdicts", [])}
    return MinutesDraft(
        summary=read.get("summary", ""),
        confidence="medium",
        confidence_reason=text("minutes.read_only_confidence"),
        items=[
            MinutesItem(item=item.position, agreement=verdicts.get(item.position, ""))
            for item in state.items
        ],
        tasks=[
            TaskInput(
                description=step["step"] + (f" ({step['effort']})" if step.get("effort") else "")
            )
            for step in read.get("plan", [])
        ],
        assumptions_to_check=list(read.get("assumptions", [])),
    )


def keep_reading(conn: sqlite3.Connection, review_id: int) -> None:
    """The person keeps the deep reading and does not take it to the assembly: its minutes
    are written from the reading alone, without another call."""
    with transaction(conn):
        state = load_review(conn, review_id)
        if not (state.status == "awaiting_person" and state.reading and not state.statements):
            raise MinutesStateError("There is no deep reading waiting for the person")
        outcomes = {item.id: moderator.item_outcome(state, item.id) for item in state.items}
        save_draft(conn, state, draft_from_reading(state), outcomes)
        conn.execute(
            "UPDATE review SET status = 'minutes_draft', updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )


# --- Markdown -------------------------------------------------------------------------------


# A sentence ends at a full stop followed by a capital: "0.25 h" and "p. ej." stay whole.
_SENTENCE_END = re.compile(r"(?<=[.!?…»])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"])")


def sentences(value: str) -> list[str]:
    """A text sentence by sentence: a proposal with its amendments is one long paragraph,
    and nobody reads that."""
    return [s.strip() for line in value.splitlines() for s in _SENTENCE_END.split(line) if s.strip()]


def _as_text(value: str) -> list[str]:
    """A text to be read: quoted whole if short, one sentence per line if long."""
    parts = sentences(value)
    if len(parts) < 3:
        return [f"> {line}".rstrip() for line in value.splitlines()]
    return [f"- {part}" for part in parts]


def _bullets(lines: list[str]) -> list[str]:
    return [f"- {line}" for line in lines] if lines else [text("minutes.none")]


def _decimal(number: float, digits: int) -> str:
    """A number as the interface writes it: 1,5 in Spanish."""
    return f"{number:.{digits}f}".replace(".", text("numbers.decimal_separator"))


def _thousands(tokens: int) -> str:
    return _decimal(tokens / 1000, 0 if tokens >= 1000 else 1)


def spending_line(spending: Spending) -> str:
    """Calls and time first: with a subscription that is what is spent. Then the cost, if
    it is paid per use, and the tokens, with those reread from the cache apart."""
    key = "minutes.spending_one" if spending.calls == 1 else "minutes.spending"
    line = text(key, calls=spending.calls, minutes=spending.minutes)
    if spending.cost is not None:
        line += " · " + text("minutes.spending_cost", cost=_decimal(spending.cost, 2))
    line += " · " + text(
        "minutes.spending_tokens",
        read=_thousands(spending.new_input_tokens),
        written=_thousands(spending.output_tokens),
    )
    if spending.cache_read_tokens:
        line += " · " + text("minutes.spending_cached", cached=_thousands(spending.cache_read_tokens))
    if spending.models:
        line += " · " + ", ".join(spending.models)
    return line


def owner_name(owner: str, names: dict[str, str]) -> str:
    """The owner as a name. The secretary is asked for a name, but may answer with the id."""
    return names.get(owner, owner)


def _final_proposal(item: dict, read_only: bool = False) -> str:
    # Without a debate there were no amendments to prosper or not.
    amended = item["incorporated"] or read_only
    key = "minutes.final_proposal" if amended else "minutes.final_proposal_unchanged"
    return text(key, text=item["final_proposal"])


def render_markdown(
    state: ReviewState, payload: dict, decision: str, decision_reason: str, number: int | None = None
) -> str:
    """The minutes in Markdown, section by section, the result first. Only approved
    minutes have a number."""
    out = _heading(state, payload, decision, number)
    out += _result(payload)
    out += _attention(payload)
    read_only = bool(payload.get("read_only"))
    if read_only:  # With the reading alone, its order of work is the plan to decide on.
        out += _reading(payload)
    if state.review_type == "assess_idea" and payload["secretary"].get("idea"):
        out += _idea(payload["secretary"]["idea"])
    if state.review_type == "explore_options" and payload["secretary"].get("options"):
        out += _options(payload["secretary"]["options"], payload["secretary"].get("recommended", ""))
    out += _agreements(payload)
    out += _tasks(payload)
    out += _ballot(state, payload)
    out += _disagreements(payload)
    out += _effort(payload)
    out += [
        "",
        f"## {text('minutes.decision')}",
        "",
        text("minutes.decision_line", decision=text(f"decisions.{decision}"), reason=decision_reason).strip(),
    ]
    # Up to here, what it takes to decide. The rest is what it rests on.
    out += ["", f"# {text('minutes.annex')}", "", text("minutes.annex_note")]
    if not read_only:
        out += _reading(payload)
    out += _findings(payload)
    out += _section("change_minds", [w for item in payload["items"] for w in item["what_would_change_minds"]])
    out += _section("assumptions", payload["secretary"]["assumptions_to_check"])
    names = payload["speakers"]
    alternatives = [amendment_line(a, names) for item in payload["items"] for a in item["alternatives"]]
    out += _section("alternatives", alternatives)
    out += _contribution(payload)
    out += _speakers(payload)
    out += _evidence(payload)
    out += _uncited(payload)
    out += _context(state, payload)
    return "\n".join([*out, ""])


# --- the sections of the minutes, each a list of lines --------------------------------------


def _section(key: str, lines: list[str]) -> list[str]:
    """A section that is only a list; "none" when it is empty."""
    return ["", f"## {text('minutes.' + key)}", "", *_bullets(lines)]


def _item_heading(item: dict) -> str:
    return text("minutes.item_heading", position=item["position"], title=item["title"])


def _heading(state: ReviewState, payload: dict, decision: str, number: int | None) -> list[str]:
    if number is None:
        title = text("minutes.title", question=state.question)
    else:
        title = text("minutes.numbered_title", number=number, question=state.question)
    status = "status_draft" if number is None else "status_approved"
    out = [
        f"# {title}",
        "",
        text(
            "minutes.status_line",
            status=text(f"minutes.{status}"),
            decision=text(f"decisions.{decision}"),
            date=date.today().isoformat(),  # the person's own day, not UTC
        ),
    ]
    if payload["is_demo"]:
        out += ["", f"> {text('minutes.demo_warning')}"]
    return out


def _not_voted(state: ReviewState, agenda_item_id: int) -> list[str]:
    """Speakers who gave no vote on an item, once the assembly voted at all."""
    votes = [v for v in state.votes if v.voter_kind == "speaker"]
    if not votes:
        return []
    voted = {v.voter_id for v in votes if v.agenda_item_id == agenda_item_id}
    return [p.id for p in state.speakers if p.id not in voted]


def outcome_label(item: dict) -> str:
    """An agreement on an amended text says so: it is not an agreement on the first one."""
    if item["outcome"] == "agreement" and item.get("incorporated"):
        return text("outcomes.agreement_amended")
    return text("outcomes." + item["outcome"])


def _result(payload: dict) -> list[str]:
    secretary = payload["secretary"]
    headline, *rest = sentences(secretary["summary"]) or [""]
    out = ["", f"## {text('minutes.result')}", "", f"**{headline}**"]
    if rest:
        out += ["", " ".join(rest)]
    out.append("")
    for item in payload["items"]:
        line = f"- **{_item_heading(item)}**: "
        if payload.get("read_only"):
            line += item["agreement"] or text("minutes.read_only_outcome")
        elif item.get("verdict"):
            line += f"{text('verdicts.' + item['verdict'])} ({outcome_label(item)})"
        else:
            line += outcome_label(item)
        out.append(line)
        if item.get("answer"):
            out.append(f"  - {text('minutes.answer', answer=item['answer'])}")
    for item in payload["items"]:
        out += _decision_as_taken(item)
    out += [
        "",
        text(
            "minutes.confidence",
            level=text(f"confidence.{secretary['confidence']}"),
            reason=secretary["confidence_reason"],
        ),
    ]
    return out


def _reading(payload: dict) -> list[str]:
    """The deep reading the review started with: its order of work, and whether the
    assembly put it to the test."""
    read = payload.get("reading")
    if not read:
        return []
    note = "reading_alone" if payload.get("read_only") else "reading_debated"
    out = ["", f"## {text('minutes.reading')}", "", text(f"minutes.{note}")]
    if read.get("plan"):
        out += ["", f"**{text('minutes.reading_plan')}**", ""]
        for number, step in enumerate(read["plan"], start=1):
            effort = f" ({step['effort']})" if step.get("effort") else ""
            out.append(f"{number}. {step['step']}{effort}")
    return out


def _hours(value: float) -> str:
    return f"{value:g}".replace(".", text("numbers.decimal_separator"))


def effort_lines(work: dict) -> list[str]:
    """The sum of the work, as sentences: the screens and the Markdown say the same."""
    lines = [text(
        "minutes.effort_total",
        total=_hours(work["total_hours"]), plan=_hours(work["plan_hours"]),
        amendments=_hours(work["amendment_hours"]),
    )]
    if work["available"] is not None:
        key = "minutes.effort_over" if work["over_by"] else "minutes.effort_within"
        lines.append(text(key, available=_hours(work["available"]), over=_hours(work["over_by"])))
    if work["without_figure"]:
        lines.append(text("minutes.effort_without_figure", count=work["without_figure"]))
    return lines


def _effort(payload: dict) -> list[str]:
    """How much work the plan and the amendments add up to. Older minutes lack it."""
    work = payload.get("effort")
    if not work:
        return []
    return ["", f"## {text('minutes.effort')}", "", text("minutes.effort_note"), "",
            *[f"- {line}" for line in effort_lines(work)]]


def _numbers(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)


def speaker_line(entry: dict) -> str:
    """What one speaker brought of their own, as a sentence; the name goes before it."""
    if entry["nothing_own"]:
        return text("minutes.speaker_nothing_own")
    parts = []
    if entry["findings_raised"]:
        parts.append(text("minutes.speaker_findings", numbers=_numbers(entry["findings_raised"])))
    if entry["amendments"]:
        parts.append(text(
            "minutes.speaker_amendments", numbers=_numbers(entry["amendments"]),
            incorporated=len(entry["amendments_incorporated"]),
        ))
    if entry["only_checker_of"]:
        parts.append(text("minutes.speaker_only_checker", numbers=_numbers(entry["only_checker_of"])))
    if entry["own_places"]:
        parts.append(text("minutes.speaker_own_places", count=entry["own_places"]))
    if entry["dissents"]:
        parts.append(text("minutes.speaker_dissents", count=entry["dissents"]))
    return "; ".join(parts) + "."


def overlap_line(overlap: dict, names: dict[str, str]) -> str:
    first, second = (names.get(i, i) for i in overlap["speakers"])
    return text("minutes.speakers_overlap", first=first, second=second, **{
        k: overlap[k] for k in ("same", "of", "percent")
    })


def attention_items(payload: dict) -> list[dict]:
    """Only what the person should look at themselves: what the app found that does not
    add up. Nothing is listed when everything does. Each item has its kind, the figure
    that sums it up and the sentence; the screens draw the figure and the Markdown says
    the sentence."""
    items = []

    def add(kind: str, figure: str, sentence: str, count: int = 2) -> None:
        # ``count`` only tells the screens whether the label is singular.
        items.append({"kind": kind, "figure": figure, "count": count, "text": sentence})

    work = payload.get("effort") or {}
    if work.get("over_by"):
        add("hours", f"+{_hours(work['over_by'])} h", text(
            "minutes.effort_over", available=_hours(work["available"]), over=_hours(work["over_by"])
        ))
    findings = payload.get("findings") or []
    missing = [f["number"] for f in findings if (f.get("citations") or {}).get("not_found")]
    if missing:
        said = text("minutes.attention_citations", numbers=_numbers(missing))
        add("citations", str(len(missing)), said, len(missing))
    if not payload.get("read_only"):
        alone = [f["number"] for f in findings if f["seen_by_one"] and not f["rebutted_by"]]
        if alone:
            said = text("minutes.attention_unchecked", numbers=_numbers(alone))
            add("unchecked", str(len(alone)), said, len(alone))
    brought = payload.get("speakers_contribution") or {}
    names = payload.get("speakers") or {}
    idle = [names.get(e["profile_id"], e["profile_id"]) for e in brought.get("speakers", [])
            if e["nothing_own"]] if brought.get("spoke") else []
    if idle:
        said = text("minutes.attention_nothing_own", names=", ".join(idle))
        add("nothing_own", str(len(idle)), said, len(idle))
    silent = sorted({p for item in payload.get("items", []) for p in item.get("not_voted", [])})
    if silent:
        said = text("minutes.attention_not_voted", names=", ".join(names.get(p, p) for p in silent))
        add("not_voted", str(len(silent)), said, len(silent))
    for overlap in brought.get("overlaps", []):
        add("overlap", f"{overlap['percent']} %", overlap_line(overlap, names))
    left_out = payload.get("files_left_out") or []
    if left_out:
        said = text("minutes.attention_left_out", count=len(left_out))
        add("left_out", str(len(left_out)), said, len(left_out))
    uncited = payload.get("uncited_files") or []
    if uncited:
        add("uncited", str(len(uncited)), text("minutes.attention_uncited", count=len(uncited)),
            len(uncited))
    return items


def attention_lines(payload: dict) -> list[str]:
    return [item["text"] for item in attention_items(payload)]


def _attention(payload: dict) -> list[str]:
    lines = attention_lines(payload)
    if not lines:
        return []
    return ["", f"## {text('minutes.attention')}", "", text("minutes.attention_note"), "",
            *[f"- {line}" for line in lines]]


def _speakers(payload: dict) -> list[str]:
    """What each speaker brought. Only when the assembly met and there is something to
    notice: with everyone bringing something of their own and nobody overlapping, the
    section would say nothing. The overlaps themselves are said once, in `_attention`."""
    brought = payload.get("speakers_contribution")
    if not brought or not brought.get("spoke"):
        return []
    if not brought["overlaps"] and not any(e["nothing_own"] for e in brought["speakers"]):
        return []
    names = payload["speakers"]
    out = ["", f"## {text('minutes.speakers_brought')}", "", text("minutes.speakers_note"), ""]
    out += [
        f"- **{names.get(e['profile_id'], e['profile_id'])}**: {speaker_line(e)}"
        for e in brought["speakers"]
    ]
    return out


MAX_UNCITED_LISTED = 25


def _uncited(payload: dict) -> list[str]:
    files = payload.get("uncited_files")
    if not files:
        return []
    listed = [f"`{path}`" for path in files[:MAX_UNCITED_LISTED]]
    if len(files) > MAX_UNCITED_LISTED:
        listed.append(text("minutes.uncited_more", count=len(files) - MAX_UNCITED_LISTED))
    return ["", f"## {text('minutes.uncited')}", "", text("minutes.uncited_note"), "",
            *[f"- {line}" for line in listed]]


def _decision_as_taken(item: dict) -> list[str]:
    """When validating: the decision that was taken, what would fail with it and what was voted."""
    if not item.get("verdict"):
        return []
    out = ["", f"### {text('minutes.decision_as_taken')} ({_item_heading(item)})", "",
           f"> {item['original_proposal']}"]
    if item.get("fails_if_unchanged"):
        out += ["", f"**{text('minutes.fails_if_unchanged')}**", ""]
        out += [f"- {line}" for line in item["fails_if_unchanged"]]
    if item["final_proposal"] != item["original_proposal"]:
        out += ["", text("minutes.voted_final_text")]
    return out


def _idea(idea: dict) -> list[str]:
    """Assessing an idea: no yes or no, but what must be true and how to test it."""
    return [
        "",
        f"## {text('minutes.idea')}",
        "",
        f"**{text('minutes.idea_must_be_true')}**",
        "",
        *_bullets(idea["must_be_true"]),
        "",
        f"**{text('minutes.idea_most_doubtful')}** {idea['most_doubtful']}",
        "",
        f"**{text('minutes.idea_cheapest_test')}** {idea['cheapest_test']}",
    ]


def _cell(value: str) -> str:
    return value.replace("|", "/").replace("\n", " ")


def _options(options: list[dict], recommended: str) -> list[str]:
    """Exploring options: each way to do it beside the others, and the one favoured."""
    backed = any(o.get("backed_by") for o in options)
    keys = ("name", "cost", "risk", "time", "backed_by") if backed else ("name", "cost", "risk", "time")
    head = [text(f"minutes.option_{k}") for k in keys]
    lines = ["", f"## {text('minutes.options')}", ""]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for o in options:
        name = f"**{_cell(o['name'])}**" + (f": {_cell(o['what'])}" if o.get("what") else "")
        cells = [name, _cell(o.get("cost", "")), _cell(o.get("risk", "")), _cell(o.get("time", ""))]
        if backed:
            cells.append(_cell(", ".join(o.get("backed_by", []))))
        lines.append("| " + " | ".join(cells) + " |")
    if recommended:
        lines += ["", f"**{text('minutes.option_recommended')}** {recommended}"]
    return lines


def _agreements(payload: dict) -> list[str]:
    names = payload["speakers"]
    out = ["", f"## {text('minutes.agreements')}"]
    for item in payload["items"]:
        out += [
            "",
            f"### {_item_heading(item)}",
            "",
            text("minutes.outcome", outcome=outcome_label(item)),
        ]
        if not item["final_proposal"]:
            out += ["", _final_proposal(item, bool(payload.get("read_only")))]
        if item["agreement"]:
            out += ["", item["agreement"]]
        if item["incorporated"]:
            out += ["", text("minutes.incorporated"), ""]
            out += [f"- {incorporated_line(a, _short_names(names))}" for a in item["incorporated"]]
    return out


def _tasks(payload: dict) -> list[str]:
    names = payload["speakers"]
    lines = []
    for task in payload["secretary"]["tasks"]:
        extra = []
        if task.get("owner"):
            extra.append(text("minutes.task_owner", owner=owner_name(task["owner"], names)))
        if task.get("due_date"):
            extra.append(text("minutes.task_due", date=task["due_date"]))
        lines.append(task["description"] + (f" ({', '.join(extra)})" if extra else ""))
    return _section("tasks", lines)


def _ballot(state: ReviewState, payload: dict) -> list[str]:
    """The speakers' votes, then the person's, apart: they are never added up."""
    names = payload["speakers"]
    exploring = state.review_type == "explore_options"
    title = "preferences" if exploring else "ballot"
    debated = not payload.get("read_only") and not exploring
    note = "vote_meaning" if debated else f"{title}_note"  # One note, not two.
    out = ["", f"## {text(f'minutes.{title}')}", "", text(f"minutes.{note}")]
    for item in payload["items"]:
        counts = item["speaker_votes"]
        out += ["", f"**{_item_heading(item)}**", ""]
        # Exploring, the options are already side by side in their table.
        compared = exploring and payload["secretary"].get("options")
        if item["final_proposal"] and not compared:
            label = "options_on_table" if exploring else "text_voted"
            out += [text(f"minutes.{label}"), "", *_as_text(item["final_proposal"]), ""]
        if not payload.get("read_only") and not exploring:  # With the reading alone, no speaker voted.
            out.append("- " + text(
                "minutes.speaker_votes",
                for_=counts["for"], against=counts["against"], abstain=counts["abstain"],
            ))
        if item.get("not_voted"):
            out.append("- " + text(
                "minutes.not_voted", names=", ".join(names.get(p, p) for p in item["not_voted"])
            ))
        for vote in item["votes"]:
            said = text("votes." + vote["vote"])
            if exploring:
                said = text("minutes.prefers", option=vote.get("prefers") or text("minutes.prefers_none"))
            indent = "" if exploring else "  "
            line = (
                f"{indent}- {names.get(vote['voter_id'], vote['voter_id'])}: "
                f"{said.rstrip('.')}. {vote['reason']}".rstrip()
            )
            if vote["preferred"]:
                line += " " + text(
                    "minutes.preferred", numbers=", ".join(str(n) for n in vote["preferred"])
                )
            out.append(line)
        person = next(
            (v for v in state.votes if v.agenda_item_id == item["id"] and v.voter_kind == "person"),
            None,
        )
        if exploring:  # There is no text for the person to vote on either: they decide.
            continue
        if person:
            line = text("minutes.person_vote", vote=text("votes." + person.vote))
            out.append(f"- {line}. {person.reason}".rstrip())
        else:
            out.append(f"- {text('minutes.person_vote_missing')}")
    return out


def _disagreements(payload: dict) -> list[str]:
    """Objections with evidence nobody answered, open disagreements and dissents."""
    names = payload["speakers"]
    secretary = payload["secretary"]
    lines = [
        text(
            "minutes.objection",
            name=names.get(objection["profile_id"], objection["profile_id"]),
            reason=objection["reason"],
        )
        for item in payload["items"]
        for objection in item["objections"]
    ]
    lines += secretary["disagreements"]
    lines += [
        text("minutes.dissent", name=names.get(d["profile_id"], d["profile_id"]), text=d["text"])
        for d in secretary["dissents"]
    ]
    return _section("disagreements", lines)


def _who(ids: list[str], names: dict[str, str]) -> str:
    return ", ".join(names.get(i, i) for i in ids)


def _short_names(names: dict[str, str]) -> dict[str, str]:
    """``Miren (Desarrolladora sénior)`` -> ``Miren``, unless two speakers share the name."""
    short = {key: name.split(" (")[0] for key, name in names.items()}
    repeated = {name for name in short.values() if list(short.values()).count(name) > 1}
    return {key: names[key] if name in repeated else name for key, name in short.items()}


def _finding_fate(finding: dict, names: dict[str, str], read_only: bool) -> tuple[int, str]:
    """What became of a finding, and how early it goes in the table: the disputed and the
    ones nobody checked first, because those are the ones to look at."""
    parts = [
        text(f"minutes.fate_{key}", names=_who(finding[key], names))
        for key in ("rebutted_by", "qualified_by", "confirmed_by") if finding[key]
    ]
    rank = 0 if finding["rebutted_by"] else 1 if finding["qualified_by"] else 3
    checks = finding.get("citations") or {}
    if not parts and not read_only:
        parts, rank = [text("minutes.fate_unchecked")], 2
    if checks.get("not_found"):
        parts, rank = [*parts, text("minutes.fate_citation_not_found")], min(rank, 2)
    elif read_only and (checks.get("verified") or checks.get("found_elsewhere")):
        parts.append(text("minutes.fate_citation_found"))
    elif read_only:  # Nobody checked it and the app had nothing to check either.
        parts.append(text("minutes.fate_no_citation"))
    return rank, "; ".join(parts)


def _findings(payload: dict) -> list[str]:
    """Every finding in one table: what it says, who raised it and what became of it.
    Minutes from before findings existed have none."""
    findings = payload.get("findings")
    if not findings:
        return []
    names = _short_names(payload["speakers"])
    read_only = bool(payload.get("read_only"))
    several_items = len(payload["items"]) > 1
    keys = ["number", *(["item"] if several_items else []), "text", "by", "fate"]
    rows = []
    for finding in findings:
        rank, fate = _finding_fate(finding, names, read_only)
        raised = _who(finding["raised_by"], names) if finding["raised_by"] else (
            text("minutes.finding_by_reading") if finding["round"] == 0 else ""
        )
        cells = [str(finding["number"]), *([str(finding["position"])] if several_items else []),
                 _cell(finding["text"]), _cell(raised), _cell(fate)]
        rows.append((rank, finding["number"], "| " + " | ".join(cells) + " |"))
    out = ["", f"## {text('minutes.findings')}", ""]
    if not read_only:
        out += [text("minutes.findings_note"), ""]
    head = [text(f"minutes.finding_col_{k}") for k in keys]
    out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(keys)]
    return out + [row for _, _, row in sorted(rows)]


def _contribution(payload: dict) -> list[str]:
    """What the rounds added to the initial reports. Older minutes do not have it."""
    added = payload.get("contribution")
    if added is None or payload.get("read_only"):
        return []  # With the reading alone there was no debate.
    names = payload["speakers"]
    # After a deep reading there are no reports: the rounds are compared with the reading.
    after = "_reading" if payload.get("reading") else ""
    lines = []
    if added.get("findings_in_rounds"):
        numbers = ", ".join(str(n) for n in added["findings_in_rounds"])
        lines.append(text("minutes.contribution_new_findings" + after, numbers=numbers))
    # Minutes written before the numbers were kept only have how many.
    for kind in ("confirmed", "rebutted"):
        if added.get(f"{kind}_numbers"):
            numbers = ", ".join(str(n) for n in added[f"{kind}_numbers"])
            lines.append(text(f"minutes.contribution_{kind}_numbers", numbers=numbers))
        elif added.get(f"findings_{kind}"):
            lines.append(text(f"minutes.contribution_{kind}", count=added[f"findings_{kind}"]))
    for change in added["position_changes"]:
        line = text(
            "minutes.position_change",
            name=names.get(change["profile_id"], change["profile_id"]),
            position=change["position"],
            before=text("stances." + change["before"]),
            after=text("stances." + change["after"]),
        )
        if change["convinced_by"]:
            line += " " + text("minutes.convinced_by", reason=change["convinced_by"])
        lines.append(line)
    if added["amendments_incorporated"]:
        numbers = ", ".join(str(n) for n in added["amendments_incorporated"])
        lines.append(text("minutes.contribution_amendments", numbers=numbers))
    if added["objections_standing"]:
        lines.append(text("minutes.contribution_objections", count=added["objections_standing"]))
    if not lines:
        lines = [text("minutes.contribution_nothing")]
    if added.get("closed_early"):
        lines.append(text("minutes.closed_early_" + added["closed_early"]))
    return ["", f"## {text('minutes.contribution')}", "", text("minutes.contribution_note" + after), "",
            *[f"- {line}" for line in lines]]


def _evidence(payload: dict) -> list[str]:
    """What the minutes rest on, and that agreement between agents is not being right."""
    out = _section(
        "evidence",
        [
            text("minutes.evidence_line", label=text("evidence_basis." + basis), count=count)
            for basis, count in sorted(payload["evidence_basis"].items())
        ],
    )
    if payload["citation_status"]:
        details = ", ".join(
            f"{text('citation_status.' + s)} {c}" for s, c in sorted(payload["citation_status"].items())
        )
        out += ["", text("minutes.citations_line", details=details)]
    return out + ["", f"> {text('minutes.agents_note')}"]


def _context(state: ReviewState, payload: dict) -> list[str]:
    """What was asked, of whom, with which files and commit, and what it cost."""
    out = ["", f"## {text('minutes.context')}", ""]
    out.append(f"- {text('minutes.question', question=state.question)}")
    out.append(f"- {text('minutes.review_type', review_type=text('review_types.' + state.review_type))}")
    out.append(f"- {text('minutes.speakers', names=', '.join(payload['speakers'].values()))}")
    out.append(f"- {files_line(payload)}")
    left_out = payload.get("files_left_out") or []
    if left_out:
        out.append(f"- {text('minutes.files_left_out', count=len(left_out), files=', '.join(left_out))}")
    for commit in payload["code_commits"].values():
        out.append(f"- {text('minutes.commit', commit=commit[:12])}")
    out.append(f"- {spending_line(Spending(**payload['spending']))}")
    return out


def _resolution(amendment: dict) -> str:
    if amendment.get("status") == "incorporated":
        return "incorporated"
    return amendment.get("resolution") or "not_debated"


def amendment_line(amendment: dict, names: dict[str, str]) -> str:
    """An amendment, what it changed, whether it went in, who wanted it and who did not."""
    def who(ids: list[str]) -> str:
        return ", ".join(names.get(i, i) for i in ids)

    line = text(
        # Without a text to change, the amendment adds its text at the end.
        "minutes.alternative" if amendment["old_text"] else "minutes.addition",
        number=amendment["number"],
        name=names.get(amendment["proposer_id"], amendment["proposer_id"]),
        old=amendment["old_text"],
        new=amendment["new_text"],
        why=text("amendment_resolution." + _resolution(amendment)),
    )
    if amendment.get("effort"):
        line += " " + text("minutes.amendment_effort", effort=amendment["effort"])
    if amendment.get("supported_by"):
        line += " " + text("minutes.supported_by", names=who(amendment["supported_by"]))
    if amendment.get("objected_by"):
        line += " " + text("minutes.objected_by", names=who(amendment["objected_by"]))
    return line


def incorporated_line(amendment: dict, names: dict[str, str]) -> str:
    """An amendment that went in, briefly: its text is already in the final one, so what
    is left to say is whose it was, what work it adds and who did not want it."""
    line = text(
        "minutes.incorporated_change" if amendment["old_text"] else "minutes.incorporated_addition",
        number=amendment["number"],
        name=names.get(amendment["proposer_id"], amendment["proposer_id"]),
        old=amendment["old_text"],
        new=amendment["new_text"],
    )
    if amendment.get("effort"):
        line += " " + text("minutes.amendment_effort", effort=amendment["effort"].rstrip("."))
    if amendment.get("objected_by"):
        who = ", ".join(names.get(i, i) for i in amendment["objected_by"])
        line += " " + text("minutes.objected_by", names=who)
    return line


def files_line(payload: dict) -> str:
    on_request = payload["files_on_request"]
    if not on_request:
        return text("minutes.files", count=payload["files_sent"])
    return text("minutes.files_on_request", count=payload["files_sent"], on_request=on_request)


# --- what the person does with the draft ------------------------------------------------------


class MinutesNotReady(NotFound):
    text_key = "errors.minutes_not_ready"


def _row(conn: sqlite3.Connection, review_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None:
        raise MinutesNotReady(review_id)
    return row


def _require_draft(row: sqlite3.Row) -> None:
    if row["status"] == "approved":
        raise MinutesStateError("Approved minutes cannot be changed; convene another review")


# Every action below checks the state inside its own transaction, so two requests
# at once cannot both pass the check: the second sees the first one's change.


def refresh_markdown(conn: sqlite3.Connection, review_id: int) -> None:
    """Re-render the draft (after a vote or decision), unless it was edited by hand.

    Call it inside a transaction, with the change that makes the text out of date.
    """
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None or row["status"] == "approved" or row["is_edited"]:
        return
    state = load_review(conn, review_id)
    markdown = render_markdown(
        state, json.loads(row["payload"]), row["decision"], row["decision_reason"]
    )
    conn.execute("UPDATE minutes SET markdown = ? WHERE id = ?", (markdown, row["id"]))


def edit_draft(conn: sqlite3.Connection, review_id: int, markdown: str) -> None:
    """The person corrects the draft by hand. From then on it is not regenerated."""
    with transaction(conn):
        _require_draft(_row(conn, review_id))
        conn.execute(
            "UPDATE minutes SET markdown = ?, is_edited = 1 WHERE review_id = ?",
            (markdown, review_id),
        )


def decide(conn: sqlite3.Connection, review_id: int, decision: Decision, reason: str = "") -> None:
    """The person's decision: accepted, rejected or pending, with the reason."""
    with transaction(conn):
        _require_draft(_row(conn, review_id))
        conn.execute(
            "UPDATE minutes SET decision = ?, decision_reason = ? WHERE review_id = ?",
            (decision, reason, review_id),
        )
        refresh_markdown(conn, review_id)


def approve(conn: sqlite3.Connection, review_id: int) -> None:
    """Approve the minutes and give them the next number of their project's minutes
    book. After this nothing in them can change."""
    with transaction(conn):
        row = _row(conn, review_id)
        _require_draft(row)
        state = load_review(conn, review_id)
        conn.execute(
            "UPDATE project SET last_minutes_number = last_minutes_number + 1 WHERE id = ?",
            (state.project_id,),
        )
        number = conn.execute(
            "SELECT last_minutes_number FROM project WHERE id = ?", (state.project_id,)
        ).fetchone()[0]
        if row["is_edited"]:
            # The person's own text is kept as they left it, under a heading written now:
            # whatever it still says of "draft" or "pending", the minutes say what is true.
            reason = f" {row['decision_reason']}" if row["decision_reason"] else ""
            markdown = "> " + text(
                "minutes.edited_heading", number=number, date=date.today().isoformat(),
                decision=text(f"decisions.{row['decision']}"),
            ) + reason + "\n\n" + row["markdown"]
        else:
            # Render once more so the text says "approved" and carries the number.
            markdown = render_markdown(
                state, json.loads(row["payload"]), row["decision"], row["decision_reason"], number=number
            )
        conn.execute(
            "UPDATE review SET status = 'approved', updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )
        conn.execute(
            "UPDATE minutes SET markdown = ?, status = 'approved', approved_at = ?, number = ? WHERE id = ?",
            (markdown, utc_now(), number, row["id"]),
        )


def get_minutes(conn: sqlite3.Connection, review_id: int) -> dict:
    row = _row(conn, review_id)
    return {
        "status": row["status"],
        "markdown": row["markdown"],
        "payload": (payload := json.loads(row["payload"])),
        "attention": attention_items(payload),
        "decision": row["decision"],
        "decision_reason": row["decision_reason"],
        "is_edited": bool(row["is_edited"]),
        "approved_at": row["approved_at"],
        "number": row["number"],
    }
