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

CheckStatus = Literal["verified", "found_elsewhere", "not_found", "assumption"]

LINE_TOLERANCE = 2
# Shorter quotes are found almost anywhere, so they prove nothing.
MIN_QUOTE_CHARS = 4
_SPACES = re.compile(r"\s+")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")


def normalise(text: str) -> str:
    return _SPACES.sub(" ", text).strip().casefold()


@dataclass(frozen=True)
class CheckResult:
    status: CheckStatus
    found_path: str | None = None
    found_line: int | None = None


def _find_line(lines: list[str], quote: str) -> int | None:
    """1-based line where the quote starts. Quotes may span several lines."""
    target = normalise(quote)
    for index in range(len(lines)):
        window = normalise(" ".join(lines[index : index + 1 + quote.count("\n")]))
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


def _in_place(evidence: Evidence, lines: list[str], line: int) -> bool:
    if evidence.basis == "document" and evidence.section:
        bounds = _sections(lines).get(normalise(evidence.section.lstrip("# ")))
        return bounds is not None and bounds[0] <= line <= bounds[1]
    if evidence.line is not None:
        target = normalise(evidence.quote or "")
        start = max(0, evidence.line - 1 - LINE_TOLERANCE)
        nearby = lines[start : evidence.line + LINE_TOLERANCE + evidence.quote.count("\n")]
        return target in normalise(" ".join(nearby))
    return True  # Only the file was given, and the quote is in it.


def check_evidence(evidence: Evidence, files: dict[str, str], person_text: str = "") -> CheckResult:
    """``files`` maps each path that was sent to its content."""
    if evidence.basis in ("assumption", "general_knowledge"):
        return CheckResult("assumption")
    if not evidence.quote or len(normalise(evidence.quote)) < MIN_QUOTE_CHARS:
        return CheckResult("not_found")
    if evidence.basis == "person":
        found = normalise(evidence.quote) in normalise(person_text)
        return CheckResult("verified" if found else "not_found")

    cited = files.get((evidence.path or "").strip().removeprefix("./"))
    if cited is not None:
        lines = cited.splitlines()
        line = _find_line(lines, evidence.quote)
        if line is not None:
            if _in_place(evidence, lines, line):
                return CheckResult("verified", evidence.path, line)
            return CheckResult("found_elsewhere", evidence.path, line)
    for path, content in files.items():
        line = _find_line(content.splitlines(), evidence.quote)
        if line is not None:
            return CheckResult("found_elsewhere", path, line)
    return CheckResult("not_found")
