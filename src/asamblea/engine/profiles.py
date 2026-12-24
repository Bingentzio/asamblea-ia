"""Profiles (participants).

Built-in profiles live in ``asamblea/profiles/*.yaml``, one per file; the file
name is the profile id. They are loaded into SQLite on every start and are
read-only: to change one, duplicate it. Copies and custom profiles live only in
the database, so an update of the built-in files never overwrites them.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections.abc import Iterable
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import Conflict, NotFound
from asamblea.engine.materials import Material
from asamblea.engine.tags import ensure_tag

# Claude Code aliases that always point to the latest model of each kind.
MODEL_ALIASES = ("opus", "sonnet", "haiku")

Category = Literal[
    "development",
    "tech_leadership",
    "product",
    "risk",
    "business",
    "general",
    "warehouse",
    "games",
]
# Packs are added per project: a warehouse profile never shows up in a games project.
Pack = Literal["warehouse", "games"]
# How hard it is to make the profile change its mind.
Stubbornness = Literal["low", "medium", "high"]
FaceStyle = Literal["", "feminine", "masculine"]
# What "reads" meant before it became a list, as old exported files may still say.
_OLD_READS = {"code": ["all"], "structure": ["structure", "docs"], "question": []}

PACKS: tuple[str, ...] = get_args(Pack)


class BuiltinProfileReadOnly(Conflict):
    text_key = "errors.builtin_profile_read_only"

    """Built-in profiles cannot be edited; duplicate them instead."""


class ProfileNotFound(NotFound):
    text_key = "errors.profile_not_found"

    pass


class ProfileData(BaseModel):
    """Editable fields of a profile, as written in a YAML file or a form."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    # The role in a word or two, shown under the name: "Seguridad", "SAT".
    title: str = ""
    role: str = ""
    category: Category = "general"
    pack: Pack | None = None
    tags: list[str] = []
    concerns: str = ""
    # The question this participant must answer in its initial report: what makes it look
    # for something the others do not.
    assignment: str = ""
    # What it does not accept: the condition under which it rebuts the text and votes against.
    red_line: str = ""
    review_focus: list[str] = []
    experience: str = ""
    stubbornness: Stubbornness = "medium"
    sources: list[str] = []
    face_seed: str | None = None
    # How the face is drawn: only its hair and facial hair depend on it. "": left to chance.
    face_style: FaceStyle = ""
    image_path: str | None = None
    # The Claude model this participant speaks with: an alias of Claude Code ("opus",
    # "sonnet", "haiku") or a full model name ("claude-opus-5-5"). Empty: the connection's.
    model: str = ""
    # The kinds of material the participant reads (see ``materials``). Empty: only the question.
    reads: list[Material] = ["all"]
    # Searches the internet, and what for: its own perspective, in its own words.
    web: bool = False
    web_focus: str = ""

    @field_validator("reads", mode="before")
    @classmethod
    def _reads_as_list(cls, value: object) -> object:
        if isinstance(value, str):
            return _OLD_READS.get(value, [value])
        return list(dict.fromkeys(value)) if isinstance(value, list) else value

    @field_validator("model")
    @classmethod
    def _known_model(cls, value: str) -> str:
        value = value.strip()
        named = value.startswith("claude-") and re.fullmatch(r"[A-Za-z0-9._\[\]-]+", value)
        if value and value not in MODEL_ALIASES and not named:
            raise ValueError(f"unknown model {value!r}: use {', '.join(MODEL_ALIASES)} or a claude-* name")
        return value


class Profile(ProfileData):
    id: str
    face_seed: str
    is_builtin: bool = False
    is_retired: bool = False
    source_profile_id: str | None = None
    # In the catalogue: the built-in profile this copy replaces (the copy in use for it).
    stands_for: str | None = None

    @property
    def label(self) -> str:
        """Name and short role, as written in the minutes: "Edurne (Seguridad)"."""
        return f"{self.name} ({self.title})" if self.title else self.name


def _builtin_folder() -> Traversable:
    return resources.files("asamblea") / "profiles"


def load_builtin_profiles(folder: Traversable | None = None) -> list[Profile]:
    folder = folder or _builtin_folder()
    profiles: list[Profile] = []
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith(".yaml"):
            continue
        profile_id = entry.name.removesuffix(".yaml")
        data = ProfileData.model_validate(yaml.safe_load(entry.read_text(encoding="utf-8")))
        profiles.append(
            Profile(
                **data.model_dump(exclude={"face_seed"}),
                id=profile_id,
                face_seed=data.face_seed or profile_id,
                is_builtin=True,
            )
        )
    return profiles


def _set_tags(conn: sqlite3.Connection, profile_id: str, tags: Iterable[str]) -> None:
    conn.execute("DELETE FROM profile_tag WHERE profile_id = ?", (profile_id,))
    for label in tags:
        slug = ensure_tag(conn, label)
        conn.execute(
            "INSERT OR IGNORE INTO profile_tag (profile_id, tag_slug) VALUES (?, ?)",
            (profile_id, slug),
        )


def _write(conn: sqlite3.Connection, profile: Profile) -> None:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO profile (
            id, name, title, role, category, pack, concerns, review_focus, experience,
            stubbornness, sources, face_seed, face_style, image_path, model, reads, web, web_focus,
            assignment, red_line, is_builtin, is_retired, source_profile_id, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (id) DO UPDATE SET
            name = excluded.name, title = excluded.title, role = excluded.role,
            category = excluded.category,
            pack = excluded.pack, concerns = excluded.concerns,
            review_focus = excluded.review_focus, experience = excluded.experience,
            stubbornness = excluded.stubbornness, sources = excluded.sources,
            face_seed = excluded.face_seed, face_style = excluded.face_style,
            image_path = excluded.image_path,
            model = excluded.model, reads = excluded.reads, web = excluded.web,
            web_focus = excluded.web_focus, assignment = excluded.assignment,
            red_line = excluded.red_line,
            is_retired = excluded.is_retired, updated_at = excluded.updated_at
        """,
        (
            profile.id,
            profile.name,
            profile.title,
            profile.role,
            profile.category,
            profile.pack,
            profile.concerns,
            json.dumps(profile.review_focus, ensure_ascii=False),
            profile.experience,
            profile.stubbornness,
            json.dumps(profile.sources, ensure_ascii=False),
            profile.face_seed,
            profile.face_style,
            profile.image_path,
            profile.model,
            json.dumps(profile.reads),
            int(profile.web),
            profile.web_focus,
            profile.assignment,
            profile.red_line,
            int(profile.is_builtin),
            int(profile.is_retired),
            profile.source_profile_id,
            now,
            now,
        ),
    )
    _set_tags(conn, profile.id, profile.tags)


def sync_builtin_profiles(conn: sqlite3.Connection, profiles: list[Profile]) -> None:
    """Load the built-in profiles. Built-ins no longer shipped are marked retired."""
    ids = [p.id for p in profiles]
    marks = ",".join("?" * len(ids))
    clash = conn.execute(
        f"SELECT id FROM profile WHERE is_builtin = 0 AND id IN ({marks})", ids
    ).fetchone()
    if clash:
        raise RuntimeError(f"A custom profile already uses the built-in id {clash['id']!r}")
    with transaction(conn):
        for profile in profiles:
            _write(conn, profile)
        conn.execute(
            f"UPDATE profile SET is_retired = 1 WHERE is_builtin = 1 AND id NOT IN ({marks})", ids
        )


def _tags_by_profile(conn: sqlite3.Connection, profile_ids: list[str]) -> dict[str, list[str]]:
    """Tags of many profiles in a single query."""
    tags: dict[str, list[str]] = {pid: [] for pid in profile_ids}
    marks = ",".join("?" * len(profile_ids))
    for r in conn.execute(
        f"SELECT profile_id, tag_slug FROM profile_tag WHERE profile_id IN ({marks})"
        " ORDER BY tag_slug",
        profile_ids,
    ):
        tags[r["profile_id"]].append(r["tag_slug"])
    return tags


def copy_in_use(column: str) -> str:
    """SQL for the person's copy that stands for the built-in profile in ``column``: the oldest
    one not retired. One rule for the catalogue, the teams and changing the model."""
    return (
        f"(SELECT c.id FROM profile c WHERE c.source_profile_id = {column}"
        " AND c.is_builtin = 0 AND c.is_retired = 0 ORDER BY c.created_at, c.id LIMIT 1)"
    )


def _from_row(row: sqlite3.Row, tags: list[str]) -> Profile:
    return Profile(
        id=row["id"],
        name=row["name"],
        title=row["title"],
        role=row["role"],
        category=row["category"],
        pack=row["pack"],
        tags=tags,
        concerns=row["concerns"],
        review_focus=json.loads(row["review_focus"]),
        experience=row["experience"],
        stubbornness=row["stubbornness"],
        sources=json.loads(row["sources"]),
        face_seed=row["face_seed"],
        face_style=row["face_style"],
        image_path=row["image_path"],
        model=row["model"],
        reads=json.loads(row["reads"]),
        web=bool(row["web"]),
        web_focus=row["web_focus"],
        assignment=row["assignment"],
        red_line=row["red_line"],
        is_builtin=bool(row["is_builtin"]),
        is_retired=bool(row["is_retired"]),
        source_profile_id=row["source_profile_id"],
        stands_for=row["stands_for"] if "stands_for" in row.keys() else None,
    )


def get_profile(conn: sqlite3.Connection, profile_id: str) -> Profile:
    row = conn.execute("SELECT * FROM profile WHERE id = ?", (profile_id,)).fetchone()
    if row is None:
        raise ProfileNotFound(profile_id)
    return _from_row(row, _tags_by_profile(conn, [profile_id])[profile_id])


def list_profiles(
    conn: sqlite3.Connection,
    packs: Iterable[str] | None = None,
    include_retired: bool = False,
) -> list[Profile]:
    """Profiles without a pack, plus those of the given packs.

    ``packs=None`` returns every pack (the full catalogue).
    """
    sql = (
        "SELECT *, CASE WHEN is_builtin = 0 AND id = "
        + copy_in_use("profile.source_profile_id")
        + " THEN source_profile_id END AS stands_for FROM profile WHERE 1 = 1"
    )
    params: list[object] = []
    if not include_retired:
        sql += " AND is_retired = 0"
        # A built-in profile changed by the person appears as its copy, not twice.
        sql += f" AND NOT (is_builtin = 1 AND {copy_in_use('profile.id')} IS NOT NULL)"
    if packs is not None:
        packs = list(packs)
        sql += " AND (pack IS NULL"
        if packs:
            sql += f" OR pack IN ({','.join('?' * len(packs))})"
            params.extend(packs)
        sql += ")"
    sql += " ORDER BY is_builtin DESC, category, name"
    rows = conn.execute(sql, params).fetchall()
    tags = _tags_by_profile(conn, [row["id"] for row in rows])
    return [_from_row(row, tags[row["id"]]) for row in rows]


def _new_id() -> str:
    return f"custom-{uuid.uuid4().hex[:12]}"


def create_profile(conn: sqlite3.Connection, data: ProfileData) -> Profile:
    profile_id = _new_id()
    profile = Profile(
        **data.model_dump(exclude={"face_seed"}),
        id=profile_id,
        face_seed=data.face_seed or profile_id,
    )
    with transaction(conn):
        _write(conn, profile)
    return get_profile(conn, profile_id)


def duplicate_profile(conn: sqlite3.Connection, profile_id: str, name: str | None = None) -> Profile:
    """Editable copy of any profile. The copy keeps the face and links to its origin."""
    original = get_profile(conn, profile_id)
    copy = original.model_copy(
        update={
            "id": _new_id(),
            "name": name or original.name,
            "is_builtin": False,
            "is_retired": False,
            "source_profile_id": original.id,
        }
    )
    with transaction(conn):
        _write(conn, copy)
    return get_profile(conn, copy.id)


def set_model(conn: sqlite3.Connection, profile_id: str, model: str) -> Profile:
    """Change the model a profile speaks with. Returns the profile that now has it.

    A built-in profile is read-only: the first change makes its copy, which replaces
    it in the catalogue, and later changes go to that copy.
    """
    current = get_profile(conn, profile_id)
    model = ProfileData(name=current.name, model=model).model
    target = current
    if current.is_builtin:
        copy = conn.execute(f"SELECT {copy_in_use('?')}", (profile_id,)).fetchone()[0]
        target = get_profile(conn, copy) if copy else duplicate_profile(conn, profile_id)
    with transaction(conn):
        conn.execute(
            "UPDATE profile SET model = ?, updated_at = ? WHERE id = ?", (model, utc_now(), target.id)
        )
    return get_profile(conn, target.id)


def update_profile(conn: sqlite3.Connection, profile_id: str, data: ProfileData) -> Profile:
    current = get_profile(conn, profile_id)
    if current.is_builtin:
        raise BuiltinProfileReadOnly(profile_id)
    updated = current.model_copy(
        update={**data.model_dump(exclude={"face_seed"}), "face_seed": data.face_seed or current.face_seed}
    )
    with transaction(conn):
        _write(conn, updated)
    return get_profile(conn, profile_id)


class InvalidProfileFile(ValueError):
    """A profile file that is not YAML, or whose fields are not a profile's."""


def export_yaml(profile: Profile) -> str:
    """The profile as a file, in the same form as the built-in ones; empty fields left out."""
    data = ProfileData.model_validate(profile.model_dump(include=set(ProfileData.model_fields)))
    fields = data.model_dump(exclude_defaults=True, exclude={"image_path"})
    fields.setdefault("face_seed", profile.face_seed)
    return yaml.safe_dump(fields, allow_unicode=True, sort_keys=False, width=100)


def import_yaml(conn: sqlite3.Connection, text: str) -> Profile:
    """A new profile from a file made by ``export_yaml`` or written by hand."""
    try:
        fields = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise InvalidProfileFile(str(error)) from None
    if not isinstance(fields, dict):
        raise InvalidProfileFile("not a profile")
    try:
        data = ProfileData.model_validate(fields)
    except ValueError as error:
        raise InvalidProfileFile(str(error)) from None
    return create_profile(conn, data)


def delete_profile(conn: sqlite3.Connection, profile_id: str) -> None:
    if get_profile(conn, profile_id).is_builtin:
        raise BuiltinProfileReadOnly(profile_id)
    with transaction(conn):
        conn.execute("DELETE FROM profile WHERE id = ?", (profile_id,))
