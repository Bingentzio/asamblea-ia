"""Tags: a fixed set from ``catalog/tags.yaml`` plus tags created on the fly."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict

from asamblea.engine.db import utc_now

_SLUG_PART = re.compile(r"[^a-z0-9]+")


class Tag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    label: str
    is_fixed: bool = False


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return _SLUG_PART.sub("_", ascii_text.lower()).strip("_")


def load_fixed_tags() -> list[Tag]:
    raw = (resources.files("asamblea.catalog") / "tags.yaml").read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    tags = [Tag(slug=slug, label=label, is_fixed=True) for slug, label in data.items()]
    for tag in tags:
        if slugify(tag.slug) != tag.slug:
            raise ValueError(f"Fixed tag slug is not normalised: {tag.slug!r}")
    return tags


def sync_fixed_tags(conn: sqlite3.Connection, tags: list[Tag]) -> None:
    """Insert or refresh fixed tags. Tags created on the fly are left untouched."""
    now = utc_now()
    for tag in tags:
        conn.execute(
            "INSERT INTO tag (slug, label, is_fixed, created_at) VALUES (?, ?, 1, ?) "
            "ON CONFLICT (slug) DO UPDATE SET label = excluded.label, is_fixed = 1",
            (tag.slug, tag.label, now),
        )


def ensure_tag(conn: sqlite3.Connection, label: str) -> str:
    """Return the slug of a tag, creating a non-fixed one if it does not exist.

    Accepts either a slug (``security``) or a shown label (``Seguridad``), so a
    tag typed in the interface reuses the fixed one instead of duplicating it.
    """
    value = label.strip()
    if conn.execute("SELECT 1 FROM tag WHERE slug = ?", (value,)).fetchone():
        return value
    # SQLite's lower() only knows ASCII ("ALMACÉN" would not match "Almacén"),
    # so labels are compared here. There are few tags.
    wanted = value.casefold()
    for row in conn.execute("SELECT slug, label FROM tag ORDER BY is_fixed DESC, slug"):
        if row["label"].casefold() == wanted:
            return row["slug"]
    slug = slugify(value)
    if not slug:
        raise ValueError("A tag needs at least one letter or digit")
    conn.execute(
        "INSERT INTO tag (slug, label, is_fixed, created_at) VALUES (?, ?, 0, ?) "
        "ON CONFLICT (slug) DO NOTHING",
        (slug, value, utc_now()),
    )
    return slug


def list_tags(conn: sqlite3.Connection) -> list[Tag]:
    rows = conn.execute("SELECT slug, label, is_fixed FROM tag ORDER BY is_fixed DESC, label")
    return [Tag(slug=r["slug"], label=r["label"], is_fixed=bool(r["is_fixed"])) for r in rows]
