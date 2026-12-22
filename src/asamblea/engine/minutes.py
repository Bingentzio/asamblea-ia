"""Minutes: the draft, the person's decision and the approval.

The secretary's answer (``MinutesDraft``) is combined with what the engine
computed without AI (votes, outcome per item, objections, amendments, citation
checks) into a payload, and rendered as Markdown in ADR form.

The draft is regenerated when the person votes or decides, until they edit the
text by hand. Approved minutes never change; the database enforces it too.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from typing import Literal

from asamblea.engine import moderator
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.schemas import MinutesDraft
from asamblea.engine.state import ReviewState, load_review
from asamblea.texts import text

Decision = Literal["accepted", "rejected", "pending"]


class MinutesStateError(RuntimeError):
    pass


# --- payload: what the minutes say, as data ------------------------------------------------


def build_payload(state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]) -> dict:
    by_item = {i.agenda_item_id: i for i in draft.items}
    items = []
    for item in state.items:
        objections = moderator.unanswered_objections(state, item.id)
        secretary = by_item.get(item.id)
        items.append(
            {
                "id": item.id,
                "position": item.position,
                "title": item.title,
                "final_proposal": state.proposals.get(item.id, ""),
                "outcome": outcomes.get(item.id, moderator.item_outcome(state, item.id)),
                "agreement": secretary.agreement if secretary else "",
                "what_would_change_minds": secretary.what_would_change_minds if secretary else [],
                "speaker_votes": moderator.tally(state, item.id, "speaker"),
                "votes": [
                    v.model_dump() for v in state.votes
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
    evidence = [e for s in state.statements for st in s.stances for e in st.evidence]
    return {
        "secretary": draft.model_dump(),
        "items": items,
        "evidence_basis": dict(Counter(e.basis for e in evidence)),
        "citation_status": dict(Counter(e.check_status for e in evidence if e.check_status)),
        "speakers": {p.id: p.label for p in state.speakers},
        "files_sent": len(state.files),
        "code_commits": state.code_commits,
    }


def save_draft(
    conn: sqlite3.Connection, state: ReviewState, draft: MinutesDraft, outcomes: dict[int, str]
) -> None:
    """Store the draft and its tasks. Must run inside the caller's transaction."""
    payload = build_payload(state, draft, outcomes)
    is_demo = _is_demo(conn, state.id)
    payload["is_demo"] = is_demo
    markdown = render_markdown(state, payload, decision="pending", decision_reason="")
    conn.execute(
        "INSERT INTO minutes (review_id, payload, markdown, created_at) VALUES (?, ?, ?, ?)",
        (state.id, json.dumps(payload, ensure_ascii=False), markdown, utc_now()),
    )
    item_ids = {i.id for i in state.items}
    for task in draft.tasks:
        conn.execute(
            "INSERT INTO task (review_id, agenda_item_id, description, owner, due_date, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                state.id,
                task.agenda_item_id if task.agenda_item_id in item_ids else None,
                task.description,
                task.owner,
                task.due_date,
                utc_now(),
            ),
        )


def _is_demo(conn: sqlite3.Connection, review_id: int) -> bool:
    row = conn.execute(
        "SELECT COUNT(*) AS calls, SUM(is_demo) AS demo FROM call_log WHERE review_id = ?",
        (review_id,),
    ).fetchone()
    return bool(row["calls"]) and row["demo"] == row["calls"]


# --- Markdown -------------------------------------------------------------------------------


def _bullets(lines: list[str]) -> list[str]:
    return [f"- {line}" for line in lines] if lines else [text("minutes.none")]


def render_markdown(
    state: ReviewState, payload: dict, decision: str, decision_reason: str, approved: bool = False
) -> str:
    secretary = payload["secretary"]
    names = payload["speakers"]
    status = "status_approved" if approved else "status_draft"
    out: list[str] = [
        f"# {text('minutes.title', question=state.question)}",
        "",
        text(
            "minutes.status_line",
            status=text(f"minutes.{status}"),
            decision=text(f"decisions.{decision}"),
            date=utc_now()[:10],
        ),
    ]
    if payload.get("is_demo"):
        out += ["", f"> {text('minutes.demo_warning')}"]

    out += ["", f"## {text('minutes.result')}", "", secretary["summary"], ""]
    for item in payload["items"]:
        out.append(
            f"- **{text('minutes.item_heading', position=item['position'], title=item['title'])}**: "
            f"{text('outcomes.' + item['outcome'])}"
        )
    out += [
        "",
        text(
            "minutes.confidence",
            level=text(f"confidence.{secretary['confidence']}"),
            reason=secretary["confidence_reason"],
        ),
    ]

    idea = secretary.get("idea")
    if state.review_type == "assess_idea" and idea:
        out += ["", f"## {text('minutes.idea')}", "", f"**{text('minutes.idea_must_be_true')}**", ""]
        out += _bullets(idea["must_be_true"])
        out += [
            "",
            f"**{text('minutes.idea_most_doubtful')}** {idea['most_doubtful']}",
            "",
            f"**{text('minutes.idea_cheapest_test')}** {idea['cheapest_test']}",
        ]

    out += ["", f"## {text('minutes.agreements')}"]
    for item in payload["items"]:
        out += [
            "",
            f"### {text('minutes.item_heading', position=item['position'], title=item['title'])}",
            "",
            text("minutes.outcome", outcome=text("outcomes." + item["outcome"])),
            "",
            text("minutes.final_proposal", text=item["final_proposal"]),
        ]
        if item["agreement"]:
            out += ["", item["agreement"]]
        if item["incorporated"]:
            out += ["", text("minutes.incorporated", count=len(item["incorporated"]))]

    out += ["", f"## {text('minutes.tasks')}", ""]
    task_lines = []
    for task in secretary["tasks"]:
        extra = []
        if task.get("owner"):
            extra.append(text("minutes.task_owner", owner=task["owner"]))
        if task.get("due_date"):
            extra.append(text("minutes.task_due", date=task["due_date"]))
        task_lines.append(task["description"] + (f" ({', '.join(extra)})" if extra else ""))
    out += _bullets(task_lines)

    out += ["", f"## {text('minutes.ballot')}", "", text("minutes.ballot_note")]
    for item in payload["items"]:
        counts = item["speaker_votes"]
        out += [
            "",
            f"**{text('minutes.item_heading', position=item['position'], title=item['title'])}**",
            "",
            "- " + text(
                "minutes.speaker_votes",
                for_=counts["for"], against=counts["against"], abstain=counts["abstain"],
            ),
        ]
        for vote in item["votes"]:
            out.append(
                f"  - {names.get(vote['voter_id'], vote['voter_id'])}: "
                f"{text('votes.' + vote['vote'])}. {vote['reason']}".rstrip()
            )
        person = next(
            (v for v in state.votes if v.agenda_item_id == item["id"] and v.voter_kind == "person"),
            None,
        )
        if person:
            line = text("minutes.person_vote", vote=text("votes." + person.vote))
            out.append(f"- {line}. {person.reason}".rstrip())
        else:
            out.append(f"- {text('minutes.person_vote_missing')}")

    out += ["", f"## {text('minutes.disagreements')}", ""]
    lines = []
    for item in payload["items"]:
        for objection in item["objections"]:
            lines.append(
                text(
                    "minutes.objection",
                    name=names.get(objection["profile_id"], objection["profile_id"]),
                    reason=objection["reason"],
                )
            )
    lines += secretary["disagreements"]
    lines += [
        text("minutes.dissent", name=names.get(d["profile_id"], d["profile_id"]), text=d["text"])
        for d in secretary["dissents"]
    ]
    out += _bullets(lines)

    out += ["", f"## {text('minutes.change_minds')}", ""]
    out += _bullets([w for item in payload["items"] for w in item["what_would_change_minds"]])

    out += ["", f"## {text('minutes.assumptions')}", ""]
    out += _bullets(secretary["assumptions_to_check"])

    out += ["", f"## {text('minutes.alternatives')}", ""]
    out += _bullets(
        [
            text(
                "minutes.alternative",
                name=names.get(a["proposer_id"], a["proposer_id"]),
                old=a["old_text"],
                new=a["new_text"],
                why=text("amendment_resolution." + (a["resolution"] or "not_debated")),
            )
            for item in payload["items"]
            for a in item["alternatives"]
        ]
    )

    out += ["", f"## {text('minutes.evidence')}", ""]
    out += _bullets(
        [
            text("minutes.evidence_line", label=text("evidence_basis." + basis), count=count)
            for basis, count in sorted(payload["evidence_basis"].items())
        ]
    )
    if payload["citation_status"]:
        details = ", ".join(
            f"{text('citation_status.' + s)} {c}" for s, c in sorted(payload["citation_status"].items())
        )
        out += ["", text("minutes.citations_line", details=details)]
    out += ["", f"> {text('minutes.agents_note')}"]

    out += ["", f"## {text('minutes.context')}", ""]
    out.append(f"- {text('minutes.question', question=state.question)}")
    out.append(f"- {text('minutes.review_type', review_type=text('review_types.' + state.review_type))}")
    out.append(f"- {text('minutes.speakers', names=', '.join(names.values()))}")
    out.append(f"- {text('minutes.files', count=payload['files_sent'])}")
    for commit in payload["code_commits"].values():
        out.append(f"- {text('minutes.commit', commit=commit[:12])}")


    out += [
        "",
        f"## {text('minutes.decision')}",
        "",
        text("minutes.decision_line", decision=text(f"decisions.{decision}"), reason=decision_reason).strip(),
        "",
    ]
    return "\n".join(out)


# --- what the person does with the draft ------------------------------------------------------


def _row(conn: sqlite3.Connection, review_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None:
        raise LookupError(review_id)
    return row


def _require_draft(row: sqlite3.Row) -> None:
    if row["status"] == "approved":
        raise MinutesStateError("Approved minutes cannot be changed; convene another review")


def refresh_markdown(conn: sqlite3.Connection, review_id: int) -> None:
    """Re-render the draft (after a vote or decision), unless it was edited by hand."""
    row = conn.execute("SELECT * FROM minutes WHERE review_id = ?", (review_id,)).fetchone()
    if row is None or row["status"] == "approved" or row["is_edited"]:
        return
    state = load_review(conn, review_id)
    markdown = render_markdown(
        state, json.loads(row["payload"]), row["decision"], row["decision_reason"]
    )
    with transaction(conn):
        conn.execute("UPDATE minutes SET markdown = ? WHERE id = ?", (markdown, row["id"]))


def edit_draft(conn: sqlite3.Connection, review_id: int, markdown: str) -> None:
    """The person corrects the draft by hand. From then on it is not regenerated."""
    _require_draft(_row(conn, review_id))
    with transaction(conn):
        conn.execute(
            "UPDATE minutes SET markdown = ?, is_edited = 1 WHERE review_id = ?",
            (markdown, review_id),
        )


def decide(conn: sqlite3.Connection, review_id: int, decision: Decision, reason: str = "") -> None:
    """The person's decision: accepted, rejected or pending, with the reason."""
    _require_draft(_row(conn, review_id))
    with transaction(conn):
        conn.execute(
            "UPDATE minutes SET decision = ?, decision_reason = ? WHERE review_id = ?",
            (decision, reason, review_id),
        )
    refresh_markdown(conn, review_id)


def approve(conn: sqlite3.Connection, review_id: int) -> None:
    """Approve the minutes. After this nothing in them can change."""
    row = _row(conn, review_id)
    _require_draft(row)
    markdown = row["markdown"]
    if not row["is_edited"]:
        # Render once more so the text says "approved".
        markdown = render_markdown(
            load_review(conn, review_id),
            json.loads(row["payload"]),
            row["decision"],
            row["decision_reason"],
            approved=True,
        )
    with transaction(conn):
        conn.execute(
            "UPDATE review SET status = 'approved', updated_at = ? WHERE id = ?",
            (utc_now(), review_id),
        )
        conn.execute(
            "UPDATE minutes SET markdown = ?, status = 'approved', approved_at = ? WHERE id = ?",
            (markdown, utc_now(), row["id"]),
        )


def get_minutes(conn: sqlite3.Connection, review_id: int) -> dict:
    row = _row(conn, review_id)
    return {
        "status": row["status"],
        "markdown": row["markdown"],
        "payload": json.loads(row["payload"]),
        "decision": row["decision"],
        "decision_reason": row["decision_reason"],
        "is_edited": bool(row["is_edited"]),
        "approved_at": row["approved_at"],
    }
