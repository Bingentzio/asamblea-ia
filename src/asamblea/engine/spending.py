"""What a review spent, read from its call log.

Every call is logged as soon as it returns, unusable answers included, so the
log is the true count. Tokens read include those served from the provider's
cache, which are also counted apart: they cost far less, so they are shown apart.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from pydantic import BaseModel, computed_field


class Spending(BaseModel):
    calls: int
    input_tokens: int
    cache_read_tokens: int = 0
    output_tokens: int
    # Real models used; empty when every answer came from the demo.
    models: list[str]
    # Only with API connections; None with a subscription or the demo.
    cost: float | None
    # From when the first call was sent to the last answer, in whole minutes; pauses included.
    minutes: int
    # Every answer came from the demo (and there was at least one).
    is_demo: bool = False

    @computed_field
    @property
    def new_input_tokens(self) -> int:
        """Tokens read for the first time: without those reread from the cache, which is
        the same text read again when a speaker opens a file in the middle of a turn."""
        return max(self.input_tokens - self.cache_read_tokens, 0)


def review_spending(conn: sqlite3.Connection, review_id: int) -> Spending:
    row = conn.execute(
        "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS input_tokens,"
        " COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,"
        " COALESCE(SUM(output_tokens), 0) AS output_tokens, SUM(cost) AS cost, SUM(is_demo) AS demo,"
        " MIN(COALESCE(started_at, created_at)) AS first, MAX(created_at) AS last"
        " FROM call_log WHERE review_id = ?",
        (review_id,),
    ).fetchone()
    models = [
        r["model"]
        for r in conn.execute(
            "SELECT DISTINCT model FROM call_log WHERE review_id = ? AND is_demo = 0 ORDER BY model",
            (review_id,),
        )
        if r["model"]
    ]
    minutes = 0
    if row["first"] and row["last"]:
        elapsed = datetime.fromisoformat(row["last"]) - datetime.fromisoformat(row["first"])
        minutes = round(elapsed.total_seconds() / 60)
    return Spending(
        calls=row["calls"],
        input_tokens=row["input_tokens"],
        cache_read_tokens=row["cache_read_tokens"],
        output_tokens=row["output_tokens"],
        models=models,
        cost=row["cost"],
        minutes=minutes,
        is_demo=bool(row["calls"]) and row["demo"] == row["calls"],
    )
