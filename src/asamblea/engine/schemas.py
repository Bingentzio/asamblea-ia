"""Shape of the answers the engine asks the model for, and how to read them.

Every step asks for JSON. Unknown fields are ignored (models add them), but the
fields the engine relies on are validated. Ids are checked later by the engine,
because only it knows which agenda items and speakers exist.

Models never see database ids: an agenda item is its number on the agenda
(``item``: 1, 2, 3) and an amendment its number within the review. The runner
translates them.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Annotated, Literal, TypeVar

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

Stance = Literal["support", "qualify", "rebut"]
Basis = Literal["code", "document", "person", "web", "general_knowledge", "assumption"]
VoteValue = Literal["for", "against", "abstain"]
Confidence = Literal["low", "medium", "high"]


class _Answer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _null_is_left_out(cls, data: object) -> object:
        """A field given as null is a field not given: models write "owner": null for
        "nobody" or "evidence": null for "none". One of those does not spoil a whole
        answer that was paid for; a required field left out still fails."""
        if isinstance(data, dict):
            return {key: value for key, value in data.items() if value is not None}
        return data


def _amendment_numbers(value: object) -> object:
    """Keep only the amendment numbers.

    Models sometimes copy the whole line from the prompt, such as
    "Amendment 11 on item 3 by qa", instead of 11. The first number is the
    amendment's; anything without a number is dropped. Unknown ids are
    ignored later by the engine.
    """
    if not isinstance(value, list):
        return value
    ids = []
    for entry in value:
        if isinstance(entry, bool):
            continue
        if isinstance(entry, int):
            ids.append(entry)
        elif isinstance(entry, str) and (number := re.search(r"\d+", entry)):
            ids.append(int(number.group()))
    return ids


AmendmentNumbers = Annotated[list[int], BeforeValidator(_amendment_numbers)]


def _line(value: object) -> object:
    """A line given as "12-14" or "L12" is read as its first number; anything else, as no line."""
    if value is None or isinstance(value, int):
        return value
    number = re.search(r"\d+", str(value))
    return int(number.group()) if number else None


_BASIS_ALIASES = {"url": "web", "internet": "web", "doc": "document", "documentation": "document",
                  "file": "code", "knowledge": "general_knowledge", "user": "person"}


def _basis(value: object) -> object:
    """An unknown basis does not throw the statement away: it becomes an assumption."""
    if isinstance(value, str):
        value = value.strip().lower().replace(" ", "_")
        value = _BASIS_ALIASES.get(value, value)
        if value not in Basis.__args__:
            return "assumption"
    return value


def _lenient(model: type[BaseModel]):
    """Drop the entries of a list that are badly formed, instead of the whole paid answer."""

    def keep_valid(value: object) -> object:
        if not isinstance(value, list):
            return []
        kept = []
        for entry in value:
            try:
                kept.append(model.model_validate(entry))
            except ValidationError:
                continue
        return kept

    return BeforeValidator(keep_valid)


class Evidence(_Answer):
    """What backs an argument. ``path``/``line``/``section``/``quote`` are checked without AI.

    Read leniently: one badly formed entry must not throw away a paid answer.
    """

    basis: Annotated[Basis, BeforeValidator(_basis)]
    path: str | None = None
    line: Annotated[int | None, BeforeValidator(_line)] = None
    section: str | None = None
    quote: str | None = None


# The citations of an answer: one that cannot be read (a bare string, a list where a
# path goes) is dropped, and the rest of the answer, which was paid for, is kept.
Citations = Annotated[list[Evidence], _lenient(Evidence)]


class ReportItem(_Answer):
    item: int
    stance: Stance
    reason: str
    evidence: Citations = []
    risks: list[str] = []


class InitialReport(_Answer):
    items: list[ReportItem] = Field(min_length=1)


class ProposalText(_Answer):
    item: int
    text: str = Field(min_length=1)


def _number(value: object) -> object:
    """A finding named "Finding 3" or "3" is read as 3."""
    if isinstance(value, str) and (number := re.search(r"\d+", value)):
        return int(number.group())
    return value


class FindingInput(_Answer):
    """One distinct claim of the initial reports, as the secretary lists it."""

    item: int
    text: str = Field(min_length=1)
    # Profile ids of everyone who said it.
    raised_by: list[str] = []


class ProposalDraft(_Answer):
    """The secretary's call after the initial reports: the first proposal of each item
    (none when validating: the decision is the proposal) and the list of findings."""

    items: list[ProposalText] = []
    findings: Annotated[list[FindingInput], _lenient(FindingInput)] = []


class AmendmentInput(_Answer):
    """Change the exact text ``old_text`` of the proposal into ``new_text``. With an empty
    ``old_text``, ``new_text`` is added at the end, as whole sentences."""

    old_text: str = ""
    new_text: str = Field(min_length=1)
    reason: str = ""
    # How much work it adds, in a few words ("2 hours", "none").
    effort: str = ""


def _amendment_or_none(value: object) -> object:
    """An amendment that cannot be applied is left out instead of spoiling a paid answer.

    Models sometimes write it as loose text ("Add: ...") or leave out the new text. The
    speaker's reason still says what they miss, and they can present it again."""
    if value is None or isinstance(value, AmendmentInput):
        return value
    try:
        return AmendmentInput.model_validate(value)
    except ValidationError:
        return None


class VoteInput(_Answer):
    # Exploring options nobody votes: the speaker says which option it prefers instead.
    vote: VoteValue = "abstain"
    prefers: str = ""
    reason: str = ""


class StatementItem(_Answer):
    item: int
    stance: Stance
    # Profile id answered, or null when speaking about the proposal itself.
    target: str | None = None
    reason: str
    evidence: Citations = []
    amendment: Annotated[AmendmentInput | None, BeforeValidator(_amendment_or_none)] = None
    objects_to_amendments: AmendmentNumbers = []
    supports_amendments: AmendmentNumbers = []
    changed_position: bool = False
    convinced_by: str | None = None
    vote: VoteInput | None = None
    # Set here, never by the model: an amendment came but could not be read.
    amendment_left_out: bool = False

    @model_validator(mode="before")
    @classmethod
    def _note_the_amendment_left_out(cls, data: object) -> object:
        if isinstance(data, dict):
            given = data.get("amendment")
            data = {**data, "amendment_left_out": given is not None and _amendment_or_none(given) is None}
        return data


class FindingStance(_Answer):
    """What a speaker says about a finding: confirm it (support), qualify it or rebut it."""

    number: Annotated[int, BeforeValidator(_number)]
    stance: Stance
    reason: str = ""
    evidence: Citations = []


class NewFinding(_Answer):
    """A finding nobody had raised, brought up during a round."""

    item: int
    text: str = Field(min_length=1)
    evidence: Citations = []


class StatementAnswer(_Answer):
    items: list[StatementItem] = Field(min_length=1)
    findings: Annotated[list[FindingStance], _lenient(FindingStance)] = []
    new_findings: Annotated[list[NewFinding], _lenient(NewFinding)] = []


class ReadingItem(_Answer):
    item: int
    proposal: str = Field(min_length=1)
    # In a sentence: whether the decision or the idea holds, and why.
    verdict: str = ""


class ReadingFinding(_Answer):
    item: int
    text: str = Field(min_length=1)
    # Where it was seen: checked without AI, like any other citation.
    evidence: Citations = []


class PlanStep(_Answer):
    step: str = Field(min_length=1)
    effort: str = ""


class DeepReading(_Answer):
    """One reader who goes through everything before the assembly: what they found, the
    proposal for each item and the order in which they would do the work."""

    summary: str = Field(min_length=1)
    items: list[ReadingItem] = Field(min_length=1)
    findings: Annotated[list[ReadingFinding], _lenient(ReadingFinding)] = []
    plan: Annotated[list[PlanStep], _lenient(PlanStep)] = []
    assumptions: list[str] = []


class MinutesItem(_Answer):
    item: int
    agreement: str
    # What was agreed, as a reply to what the person raised: yes, no, not yet...
    answer: str = ""
    what_would_change_minds: list[str] = []
    # Only when validating a decision: what would go wrong if it stayed as it was taken.
    fails_if_unchanged: list[str] = []


class Dissent(_Answer):
    profile_id: str
    text: str


def iso_date(value: object) -> str | None:
    """A date as YYYY-MM-DD, or None. Dates are compared as text to tell what is
    overdue, so anything else ("15/01/2027", "en enero") must not be stored: day
    first is read as such, and what is not a date is dropped."""
    written = str(value or "").strip()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(written, pattern).date().isoformat()
        except ValueError:
            continue
    return None


class TaskInput(_Answer):
    description: str
    owner: str = ""
    due_date: str | None = None
    item: int | None = None

    @field_validator("due_date", mode="before")
    @classmethod
    def _a_real_date(cls, value: object) -> str | None:
        return iso_date(value)


class IdeaAssessment(_Answer):
    """For "assess an idea": no plain yes or no."""

    must_be_true: list[str] = []
    most_doubtful: str = ""
    cheapest_test: str = ""


class OptionCompared(_Answer):
    """For "explore options": one way to do it, beside the others."""

    name: str
    what: str = ""
    cost: str = ""
    risk: str = ""
    time: str = ""
    backed_by: list[str] = []


class MinutesDraft(_Answer):
    summary: str
    confidence: Confidence = "medium"
    confidence_reason: str = ""
    items: list[MinutesItem] = []
    disagreements: list[str] = []
    dissents: list[Dissent] = []
    tasks: list[TaskInput] = []
    assumptions_to_check: list[str] = []
    # Only when assessing an idea.
    idea: IdeaAssessment | None = None
    # Only when exploring options.
    options: list[OptionCompared] = []
    recommended: str = ""


class ModelOutputError(ValueError):
    """The model did not answer with the JSON that was asked for."""


Model = TypeVar("Model", bound=BaseModel)

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_answer(text: str, model: type[Model]) -> Model:
    """Read a JSON answer, tolerating a Markdown code fence or text around the object.

    The first complete JSON object is used; anything after it is ignored.
    """
    cleaned = text.strip()
    fenced = _FENCE.match(cleaned)
    if fenced:
        cleaned = fenced.group(1)
    start = cleaned.find("{")
    if start == -1:
        raise ModelOutputError("The answer has no JSON object")
    try:
        data, _ = json.JSONDecoder().raw_decode(cleaned, start)
        return model.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as error:
        raise ModelOutputError(str(error)) from error
