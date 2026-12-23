"""Full record of a review, exported as JSONL: one model call per line, in order."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator

CALL_FIELDS = (
    "id", "task", "profile_id", "round", "system", "prompt", "response", "model",
    "is_demo", "input_tokens", "cache_read_tokens", "output_tokens", "cost", "created_at",
)


def call_log_lines(conn: sqlite3.Connection, review_id: int) -> Iterator[str]:
    rows = conn.execute(
        f"SELECT {', '.join(CALL_FIELDS)} FROM call_log WHERE review_id = ? ORDER BY id",
        (review_id,),
    )
    for row in rows:
        record = {field: row[field] for field in CALL_FIELDS}
        record["is_demo"] = bool(record["is_demo"])
        yield json.dumps(record, ensure_ascii=False)


def export_call_log(conn: sqlite3.Connection, review_id: int) -> str:
    return "".join(line + "\n" for line in call_log_lines(conn, review_id))
