"""How much work a decision adds up to, counted without AI.

The deep reading says what each step of its plan takes, and each amendment says the work
it adds. Speakers adding it up by hand get different totals; the app adds it once.
"""

from __future__ import annotations

import re

from asamblea.engine.state import ReviewState

_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HOURS = re.compile(_NUMBER + r"\s*(?:h\b|hrs?\b|horas?\b|hours?\b)", re.IGNORECASE)
_MINUTES = re.compile(_NUMBER + r"\s*(?:min\b|mins\b|minutos?\b|minutes?\b)", re.IGNORECASE)
_RANGE_START = re.compile(
    _NUMBER + r"\s*(?:-|–|a|to)\s*(?=" + _NUMBER + r"\s*(?:h\b|hrs?\b|horas?\b|hours?\b))",
    re.IGNORECASE,
)
_HALF_HOUR = re.compile(r"\b(media hora|half an hour)\b", re.IGNORECASE)


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def hours(text: str) -> float | None:
    """The hours a text like "1,5 horas", "2 h" or "45 min" says. None when it gives no
    figure in hours or minutes: it is counted apart, never guessed. A range ("2-3 horas")
    counts by its higher figure, the cautious reading."""
    found = 0.0
    seen = False
    # The lower figure of a range goes out, so that each range counts once, by its top.
    text = _RANGE_START.sub("", text)
    for pattern, per_hour in ((_HOURS, 1.0), (_MINUTES, 60.0)):
        for match in pattern.finditer(text):
            found += _number(match.group(1)) / per_hour
            seen = True
    if _HALF_HOUR.search(text):
        found += 0.5
        seen = True
    return found if seen else None


def summary(state: ReviewState) -> dict | None:
    """The work of the plan and of the amendments that went in, and whether it goes over
    the hours the person has. None when nothing gives a figure and no limit was set."""
    plan = [hours(step.get("effort", "")) for step in (state.reading or {}).get("plan", [])]
    incorporated = [a for a in state.amendments if a.status == "incorporated"]
    pending = [a for a in state.amendments if a.status == "pending"]
    added = [hours(a.effort) for a in incorporated]
    waiting = [hours(a.effort) for a in pending]
    if not any(h is not None for h in plan + added + waiting) and state.hours_available is None:
        return None
    plan_hours = sum(h for h in plan if h is not None)
    amendment_hours = sum(h for h in added if h is not None)
    total = round(plan_hours + amendment_hours, 2)
    return {
        "plan_hours": round(plan_hours, 2),
        "amendment_hours": round(amendment_hours, 2),
        "pending_hours": round(sum(h for h in waiting if h is not None), 2),
        "total_hours": total,
        # Steps and amendments that give no figure: the total does not count them.
        "without_figure": sum(h is None for h in plan) + sum(h is None for h in added),
        "available": state.hours_available,
        "over_by": (
            round(total - state.hours_available, 2)
            if state.hours_available is not None and total > state.hours_available
            else 0
        ),
    }
