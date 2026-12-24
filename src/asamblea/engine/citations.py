"""Citation check, without AI.

It confirms that what is quoted exists, not that the argument is right:

* ``verified``: the quote is where the citation says (file and line, or
  document and section). A line number may be off by a couple of lines.
* ``found_elsewhere``: the quote exists, but in another place.
* ``not_found``: the quote does not exist in anything that was sent.
* ``assumption``: nothing to check (an assumption or general knowledge).

Data given by the person is checked against their question and notes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from asamblea.engine.schemas import Evidence

CheckStatus = Literal["verified", "found_elsewhere", "not_found", "assumption", "unchecked"]

LINE_TOLERANCE = 2
# Shorter quotes are found almost anywhere, so they prove nothing.
MIN_QUOTE_CHARS = 4
# A quote this short ("self", "return x") is in many places: it counts only where the
# citation says it is, by line or by section, never for being somewhere in the material.
SHORT_QUOTE_CHARS = 12
_SPACES = re.compile(r"\s+")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")


def normalise(text: str) -> str:
    return _SPACES.sub(" ", text).strip().casefold()


@dataclass(frozen=True)
class CheckResult:
    status: CheckStatus
    found_path: str | None = None
    found_line: int | None = None


# A quote written in one line may be wrapped over this many more in the file (Markdown).
MAX_WRAPPED_LINES = 3


def _find_line(lines: list[str], quote: str) -> int | None:
    """1-based line where the quote starts. Quotes may span several lines, and a quote
    given in one line may be cut over a few in the file: the narrowest window is tried
    first, so the line found is where the quote begins."""
    target = normalise(quote)
    span = 1 + quote.count("\n")
    for extra in range(MAX_WRAPPED_LINES + 1):
        for index in range(len(lines)):
            window = normalise(" ".join(lines[index : index + span + extra]))
            if target in window:
                return index + 1
    return None


def _sections(lines: list[str]) -> dict[str, tuple[int, int]]:
    """Markdown heading -> (first line, last line), 1-based and inclusive."""
    found: list[tuple[str, int]] = []
    for number, line in enumerate(lines, start=1):
        match = _HEADING.match(line)
        if match:
            found.append((normalise(match.group(1)), number))
    sections: dict[str, tuple[int, int]] = {}
    for position, (title, start) in enumerate(found):
        end = found[position + 1][1] - 1 if position + 1 < len(found) else len(lines)
        sections.setdefault(title, (start, end))
    return sections


def _section_bounds(sections: dict[str, tuple[int, int]], cited: str) -> tuple[int, int] | None:
    """The section a citation names. Models give the heading with its hashes, only its
    last part ("Guide > 2. Install") or a piece of it ("Install" for "2. Install")."""
    wanted = normalise(cited.lstrip("# "))
    last = normalise(cited.split(">")[-1].lstrip("# "))
    for name in (wanted, last):
        if name in sections:
            return sections[name]
    for title, bounds in sections.items():
        if last and last in title:
            return bounds
    return None


def _cited_place(evidence: Evidence, lines: list[str]) -> tuple[int, int, bool]:
    """Lines (0-based, end exclusive) the citation points to, a section or a line, and
    whether it points anywhere: without a place, the whole file."""
    if evidence.basis == "document" and evidence.section:
        bounds = _section_bounds(_sections(lines), evidence.section)
        if bounds:
            return bounds[0] - 1, bounds[1], True
    if evidence.line is not None and evidence.line >= 1:
        start = max(0, evidence.line - 1 - LINE_TOLERANCE)
        return start, evidence.line + LINE_TOLERANCE + (evidence.quote or "").count("\n"), True
    return 0, len(lines), False


def check_evidence(evidence: Evidence, files: dict[str, str], person_text: str = "") -> CheckResult:
    """``files`` maps each path that was sent to its content."""
    if evidence.basis in ("assumption", "general_knowledge"):
        return CheckResult("assumption")
    if evidence.basis == "web":
        # A web page is not kept: what it said cannot be checked without AI.
        return CheckResult("unchecked")
    if not evidence.quote or len(normalise(evidence.quote)) < MIN_QUOTE_CHARS:
        return CheckResult("not_found")
    if evidence.basis == "person":
        found = normalise(evidence.quote) in normalise(person_text)
        return CheckResult("verified" if found else "not_found")

    path = (evidence.path or "").strip().removeprefix("./")
    cited = files.get(path)
    short = len(normalise(evidence.quote)) < SHORT_QUOTE_CHARS
    if cited is not None:
        lines = cited.splitlines()
        start, end, placed = _cited_place(evidence, lines)
        line = _find_line(lines[start:end], evidence.quote)
        # A section was named and the document has none like it: the words may be
        # there, but not where the citation says.
        astray = evidence.basis == "document" and bool(evidence.section) and not placed
        if line is not None and (placed or not short):
            return CheckResult("found_elsewhere" if astray else "verified", path, start + line)
    if short:
        return CheckResult("not_found")
    if cited is not None:
        line = _find_line(lines, evidence.quote)
        if line is not None:
            return CheckResult("found_elsewhere", path, line)
    for path, content in files.items():
        line = _find_line(content.splitlines(), evidence.quote)
        if line is not None:
            return CheckResult("found_elsewhere", path, line)
    return CheckResult("not_found")
