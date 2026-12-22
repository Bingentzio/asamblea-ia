"""Shape of the answers the engine asks the model for, and how to read them.

Every step asks for JSON. Unknown fields are ignored (models add them), but the
fields the engine relies on are validated. Ids are checked later by the engine,
because only it knows which agenda items and speakers exist.
"""

from __future__ import annotations

import json
import re
from typing import Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Stance = Literal["support", "qualify", "rebut"]
Basis = Literal["code", "document", "person", "general_knowledge", "assumption"]
VoteValue = Literal["for", "against", "abstain"]
Confidence = Literal["low", "medium", "high"]


class _Answer(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Evidence(_Answer):
    """What backs an argument. ``path``/``line``/``section``/``quote`` are checked without AI."""

    basis: Basis
    path: str | None = None
    line: int | None = None
    section: str | None = None
    quote: str | None = None


class ReportItem(_Answer):
    agenda_item_id: int
    stance: Stance
    reason: str
    evidence: list[Evidence] = []
    risks: list[str] = []


class InitialReport(_Answer):
    items: list[ReportItem] = Field(min_length=1)


class ProposalText(_Answer):
    agenda_item_id: int
    text: str = Field(min_length=1)


class ProposalDraft(_Answer):
    items: list[ProposalText] = Field(min_length=1)


class AmendmentInput(_Answer):
    """Change the exact text ``old_text`` of the proposal into ``new_text``."""

    old_text: str = Field(min_length=1)
    new_text: str
    reason: str = ""


class VoteInput(_Answer):
    vote: VoteValue
    reason: str = ""


class StatementItem(_Answer):
    agenda_item_id: int
    stance: Stance
    # Profile id answered, or null when speaking about the proposal itself.
    target: str | None = None
    reason: str
    evidence: list[Evidence] = []
    amendment: AmendmentInput | None = None
    objects_to_amendments: list[int] = []
    changed_position: bool = False
    convinced_by: str | None = None
    vote: VoteInput | None = None


class StatementAnswer(_Answer):
    items: list[StatementItem] = Field(min_length=1)


class MinutesItem(_Answer):
    agenda_item_id: int
    agreement: str
    what_would_change_minds: list[str] = []


class Dissent(_Answer):
    profile_id: str
    text: str


class TaskInput(_Answer):
    description: str
    owner: str = ""
    due_date: str | None = None
    agenda_item_id: int | None = None


class MinutesDraft(_Answer):
    summary: str
    confidence: Confidence = "medium"
    confidence_reason: str = ""
    items: list[MinutesItem] = []
    disagreements: list[str] = []
    dissents: list[Dissent] = []
    tasks: list[TaskInput] = []
    assumptions_to_check: list[str] = []
    final_proposal: str = ""


class ModelOutputError(ValueError):
    """The model did not answer with the JSON that was asked for."""


Model = TypeVar("Model", bound=BaseModel)

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_answer(text: str, model: type[Model]) -> Model:
    """Read a JSON answer, tolerating a Markdown code fence or text around the object."""
    cleaned = text.strip()
    fenced = _FENCE.match(cleaned)
    if fenced:
        cleaned = fenced.group(1)
    if not cleaned.startswith("{"):
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ModelOutputError("The answer has no JSON object")
        cleaned = cleaned[start : end + 1]
    try:
        return model.model_validate(json.loads(cleaned))
    except (json.JSONDecodeError, ValidationError) as error:
        raise ModelOutputError(str(error)) from error
