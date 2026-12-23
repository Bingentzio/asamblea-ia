"""Demo connection: sample answers, no account and no cost.

For the review steps it builds JSON answers with the shape the engine expects,
reading the review attached to the request (agenda, proposals, pending
amendments, real lines of the files sent). That way the whole engine runs end
to end, citations included: some quotes are real, some point to the wrong line
and some are invented, so every citation status shows up.

Every result is flagged ``is_demo=True`` and every text starts with "[Demo]".
Answers are deterministic: the same review gives the same debate every time.
"""

from __future__ import annotations

import hashlib
import json
import random
from functools import cache
from importlib import resources

import yaml

from asamblea.engine import moderator
from asamblea.engine.connections.base import CompletionRequest, CompletionResult
from asamblea.engine.state import ReviewState

DEMO_MODEL = "demo"
CITABLE_LINES_PER_FILE = 30


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def citable_lines(review: ReviewState) -> list[dict]:
    """A few real lines per file sent, with the Markdown section they are in."""
    found = []
    for path, content in review.files.items():
        kept = 0
        section = None
        for number, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                section = stripped.lstrip("# ").strip()
                continue
            if len(stripped) >= 12 and kept < CITABLE_LINES_PER_FILE:
                found.append({"path": path, "line": number, "text": stripped, "section": section})
                kept += 1
    return found


@cache
def load_samples() -> dict:
    """Read once per process. Treat the result as read-only."""
    raw = (resources.files("asamblea.engine.connections") / "demo_samples.yaml").read_text(
        encoding="utf-8"
    )
    return yaml.safe_load(raw)


class DemoProvider:
    kind = "demo"

    def __init__(self, samples: dict | None = None) -> None:
        self.samples = samples if samples is not None else load_samples()
        if "default" not in self.samples:
            raise ValueError("Demo samples need a 'default' entry")

    def complete(self, request: CompletionRequest) -> CompletionResult:
        rng = random.Random(self._seed(request))
        builder = {
            "initial_report": self._initial_report,
            "deep_reading": self._deep_reading,
            "proposal": self._proposal,
            "findings": self._proposal,
            "statement": self._statement,
            "minutes": self._minutes,
            "question_speaker": self._answer,
            "question_secretary": self._answer,
            "question_all": self._answers,
        }.get(request.task)
        if builder and request.review is not None:
            text = json.dumps(builder(rng, request, request.review), ensure_ascii=False)
        else:
            options = self.samples.get(request.task) or self.samples["default"]
            text = rng.choice(options).strip()
        return CompletionResult(
            text=text,
            model=DEMO_MODEL,
            is_demo=True,
            input_tokens=_estimate_tokens(request.system + request.prompt),
            output_tokens=_estimate_tokens(text),
            cost=None,
        )

    @staticmethod
    def _seed(request: CompletionRequest) -> int:
        key = f"{request.task}|{request.speaker_id or ''}|{request.prompt}".encode()
        return int.from_bytes(hashlib.sha256(key).digest()[:8], "big")

    # --- pieces ----------------------------------------------------------------------

    def _stance(self, rng: random.Random, review: ReviewState, speaker_id: str | None) -> str:
        speaker = review.speaker(speaker_id) if speaker_id else None
        if speaker and speaker.category == "general":  # The devil's advocate.
            return "rebut"
        weights = {"low": (5, 3, 1), "medium": (3, 4, 2), "high": (2, 3, 4)}
        stubbornness = speaker.stubbornness if speaker else "medium"
        return rng.choices(["support", "qualify", "rebut"], weights[stubbornness])[0]

    def _evidence(self, rng: random.Random, review: ReviewState, sound: bool = False) -> list[dict]:
        """A citation of the material, sometimes wrong on purpose so the check has something
        to catch. ``sound``: always a real one, where the debate must not hang on luck."""
        lines = citable_lines(review)
        roll = 0.5 if sound else rng.random()
        if not lines or roll < 0.25:
            return [{"basis": rng.choice(["assumption", "general_knowledge"])}]
        cited = rng.choice(lines)
        is_document = cited["path"].lower().endswith((".md", ".markdown", ".txt"))
        evidence = {"basis": "document" if is_document else "code", "path": cited["path"]}
        if is_document and cited.get("section"):
            evidence["section"] = cited["section"]
        else:
            evidence["line"] = cited["line"]
        evidence["quote"] = cited["text"]
        if roll > 0.92:
            evidence["quote"] = rng.choice(self.samples["invented_quotes"])
        elif roll > 0.85 and "line" in evidence:
            evidence["line"] = cited["line"] + 40  # Real quote, wrong place.
        return [evidence]

    def _reason(self, rng: random.Random, stance: str) -> str:
        return rng.choice(self.samples["reasons"][stance])

    # --- one builder per task ---------------------------------------------------------

    def _answer(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        return {"answer": rng.choice(self.samples["answers"])}

    def _answers(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        return {
            "answers": [
                {"speaker_id": p.id, "answer": rng.choice(self.samples["answers"])} for p in review.speakers
            ]
        }

    def _initial_report(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        items = []
        for item in review.items:
            stance = self._stance(rng, review, request.speaker_id)
            items.append(
                {
                    "item": item.position,
                    "stance": stance,
                    "reason": self._reason(rng, stance),
                    "evidence": self._evidence(rng, review),
                    "risks": rng.sample(self.samples["risks"], k=2),
                }
            )
        return {"items": items}

    def _deep_reading(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        """The reading before the assembly: a few findings, a proposal per item and an
        order of work."""
        read = self.samples["reading"]
        risks = rng.sample(self.samples["risks"], k=min(4, len(self.samples["risks"])))
        return {
            "summary": rng.choice(read["summary"]),
            "items": [
                {
                    "item": item.position,
                    "verdict": rng.choice(read["verdict"]),
                    "proposal": rng.choice(self.samples["proposal"]).format(title=item.title),
                }
                for item in review.items
            ],
            "findings": [
                {"item": review.items[i % len(review.items)].position, "text": risk,
                 "evidence": self._evidence(rng, review)}
                for i, risk in enumerate(risks)
            ],
            "plan": read["plan"],
            "assumptions": rng.sample(read["assumptions"], k=1),
        }

    def _proposal(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        """The secretary after the reports: each risk the reports named, once, with who
        named it; and the first proposal, unless a decision is being validated."""
        raised: dict[tuple[int, str], list[str]] = {}
        for statement in review.statements_in(0):
            for stance in statement.stances:
                for risk in stance.risks:
                    key = (review.position_of(stance.agenda_item_id), risk)
                    raised.setdefault(key, []).append(statement.profile_id)
        answer: dict = {
            "findings": [
                {"item": item, "text": risk, "raised_by": speakers}
                for (item, risk), speakers in list(raised.items())[:8]
            ]
        }
        if request.task == "proposal":
            answer["items"] = [
                {
                    "item": item.position,
                    "text": rng.choice(self.samples["proposal"]).format(title=item.title),
                }
                for item in review.items
            ]
        return answer

    def _on_findings(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> list:
        """A stance on a few findings of others, first those only one speaker saw."""
        if review.votes_only(request.round):
            return []
        others = [f for f in review.findings if request.speaker_id not in f.raised_by]
        # When every speaker named every finding, they still look into them: a sample
        # debate with nothing said about its findings would show an empty screen.
        others = others or list(review.findings)
        others.sort(key=lambda f: len(f.raised_by))
        said = []
        for finding in others[:2]:
            stance = rng.choices(["support", "qualify", "rebut"], (4, 2, 1))[0]
            # A confirmation is its citation, without words.
            reason = "" if stance == "support" else rng.choice(self.samples["finding_reasons"][stance])
            said.append(
                {
                    "number": finding.number,
                    "stance": stance,
                    "reason": reason,
                    # Checking a finding is citing where it was seen: a sample debate in
                    # which no confirmation counted would show nothing of how that works.
                    "evidence": self._evidence(rng, review, sound=True),
                }
            )
        return said

    def _statement(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        others = [p.id for p in review.speakers if p.id != request.speaker_id]
        pending = [
            a.number for a in review.amendments
            if a.status == "pending" and a.proposer_id != request.speaker_id
        ]
        is_final = request.round == review.final_round
        items = []
        for item in review.items:
            stance = self._stance(rng, review, request.speaker_id)
            entry: dict = {
                "item": item.position,
                "stance": stance,
                "target": rng.choice(others) if others and rng.random() < 0.6 else None,
                "reason": self._reason(rng, stance),
                "evidence": self._evidence(rng, review),
                "amendment": None,
                "supports_amendments": [a for a in pending if rng.random() < 0.3],
                "objects_to_amendments": [a for a in pending if rng.random() < 0.2],
                "changed_position": False,
                "convinced_by": None,
            }
            words = review.proposals.get(item.id, "").split()
            # The first to speak in the rounds always amends item 1, so every demo shows
            # how amendments work; after that, by chance.
            first_amendment = not review.amendments and item.position == 1
            if not is_final and len(words) >= 4 and (first_amendment or rng.random() < 0.35):
                old_text = " ".join(words[-3:])
                entry["amendment"] = {
                    "old_text": old_text,
                    "new_text": old_text + rng.choice(self.samples["amendment_suffix"]),
                    "reason": "[Demo] Deja la propuesta más concreta.",
                }
            if rng.random() < 0.15:
                entry["changed_position"] = True
                entry["convinced_by"] = rng.choice(self.samples["convinced_by"])
            if is_final:
                vote = {"support": "for", "rebut": "against"}.get(stance) or rng.choice(
                    ["for", "abstain"]
                )
                entry["vote"] = {"vote": vote, "reason": rng.choice(self.samples["vote_reasons"][vote])}
                if review.review_type == "explore_options":  # Nobody votes: each one chooses.
                    option = rng.choice(self.samples["minutes"]["options"])["name"]
                    entry["vote"] = {"prefers": option, "reason": entry["vote"]["reason"]}
            items.append(entry)
        return {"items": items, "findings": self._on_findings(rng, request, review), "new_findings": []}

    def _minutes(self, rng: random.Random, request: CompletionRequest, review: ReviewState) -> dict:
        texts = self.samples["minutes"]
        against = sorted(
            {v.voter_id for v in review.votes if v.voter_kind == "speaker" and v.vote == "against"}
        )
        return {
            "summary": texts["summary"][0].format(count=len(review.items)),
            "confidence": rng.choice(["low", "medium"]),
            "confidence_reason": texts["confidence_reason"][0],
            "items": [
                {
                    "item": item.position,
                    "agreement": texts["agreement"][moderator.item_outcome(review, item.id)],
                    "answer": texts["answer"][0],
                    "what_would_change_minds": rng.sample(texts["what_would_change_minds"], k=1),
                    "fails_if_unchanged": (
                        texts["fails_if_unchanged"] if review.review_type == "validate_decision" else []
                    ),
                }
                for item in review.items
            ],
            "disagreements": texts["disagreement"] if against else [],
            "dissents": [
                {"profile_id": pid, "text": "[Demo] Mantiene su oposición por el riesgo señalado."}
                for pid in against
            ],
            "tasks": [{"description": t, "owner": "", "due_date": None} for t in texts["task"]],
            "assumptions_to_check": texts["assumption"],
            "idea": texts["idea"] if review.review_type == "assess_idea" else None,
            "options": texts["options"] if review.review_type == "explore_options" else [],
            "recommended": texts["recommended"] if review.review_type == "explore_options" else "",
        }
