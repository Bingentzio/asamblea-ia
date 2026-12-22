"""Demo connection: sample answers, no account and no cost.

For the review steps it builds JSON answers with the shape the engine expects,
from the request ``metadata`` (agenda item ids, proposals, real lines of the
files sent). That way the whole engine runs end to end, citations included:
some quotes are real, some point to the wrong line and some are invented, so
every citation status shows up.

Every result is flagged ``is_demo=True`` and every text starts with "[Demo]".
Answers are deterministic: the same review gives the same debate every time.
"""

from __future__ import annotations

import hashlib
import json
import random
from importlib import resources

import yaml

from asamblea.engine.connections.base import CompletionRequest, CompletionResult

DEMO_MODEL = "demo"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def load_samples() -> dict:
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
            "proposal": self._proposal,
            "statement": self._statement,
            "minutes": self._minutes,
        }.get(request.task)
        if builder and request.metadata.get("agenda_item_ids"):
            text = json.dumps(builder(rng, request.metadata), ensure_ascii=False)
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

    def _stance(self, rng: random.Random, speaker: dict) -> str:
        if speaker.get("category") == "general":  # The devil's advocate.
            return "rebut"
        weights = {"low": (5, 3, 1), "medium": (3, 4, 2), "high": (2, 3, 4)}
        return rng.choices(
            ["support", "qualify", "rebut"], weights[speaker.get("stubbornness", "medium")]
        )[0]

    def _evidence(self, rng: random.Random, lines: list[dict]) -> list[dict]:
        roll = rng.random()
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

    def _initial_report(self, rng: random.Random, meta: dict) -> dict:
        speaker = meta.get("speaker", {})
        items = []
        for item_id in meta["agenda_item_ids"]:
            stance = self._stance(rng, speaker)
            items.append(
                {
                    "agenda_item_id": item_id,
                    "stance": stance,
                    "reason": self._reason(rng, stance),
                    "evidence": self._evidence(rng, meta.get("citable_lines", [])),
                    "risks": rng.sample(self.samples["risks"], k=2),
                }
            )
        return {"items": items}

    def _proposal(self, rng: random.Random, meta: dict) -> dict:
        return {
            "items": [
                {
                    "agenda_item_id": item["id"],
                    "text": rng.choice(self.samples["proposal"]).format(title=item["title"]),
                }
                for item in meta["agenda"]
            ]
        }

    def _statement(self, rng: random.Random, meta: dict) -> dict:
        speaker = meta.get("speaker", {})
        others = [s for s in meta.get("speaker_ids", []) if s != speaker.get("id")]
        pending = meta.get("pending_amendment_ids", [])
        items = []
        for item_id in meta["agenda_item_ids"]:
            stance = self._stance(rng, speaker)
            entry: dict = {
                "agenda_item_id": item_id,
                "stance": stance,
                "target": rng.choice(others) if others and rng.random() < 0.6 else None,
                "reason": self._reason(rng, stance),
                "evidence": self._evidence(rng, meta.get("citable_lines", [])),
                "amendment": None,
                "objects_to_amendments": [a for a in pending if rng.random() < 0.2],
                "changed_position": False,
                "convinced_by": None,
            }
            proposal = meta.get("proposals", {}).get(str(item_id), "")
            words = proposal.split()
            if not meta.get("is_final") and len(words) >= 4 and rng.random() < 0.35:
                old_text = " ".join(words[-3:])
                entry["amendment"] = {
                    "old_text": old_text,
                    "new_text": old_text + rng.choice(self.samples["amendment_suffix"]),
                    "reason": "[Demo] Deja la propuesta más concreta.",
                }
            if rng.random() < 0.15:
                entry["changed_position"] = True
                entry["convinced_by"] = rng.choice(self.samples["convinced_by"])
            if meta.get("is_final"):
                vote = {"support": "for", "rebut": "against"}.get(stance) or rng.choice(
                    ["for", "abstain"]
                )
                entry["vote"] = {"vote": vote, "reason": rng.choice(self.samples["vote_reasons"][vote])}
            items.append(entry)
        return {"items": items}

    def _minutes(self, rng: random.Random, meta: dict) -> dict:
        texts = self.samples["minutes"]
        outcomes = meta.get("outcomes", {})
        against = sorted({v["voter_id"] for v in meta.get("votes", []) if v["vote"] == "against"})
        return {
            "summary": texts["summary"][0].format(count=len(meta["agenda_item_ids"])),
            "confidence": rng.choice(["low", "medium"]),
            "confidence_reason": texts["confidence_reason"][0],
            "items": [
                {
                    "agenda_item_id": item_id,
                    "agreement": texts["agreement"][outcomes.get(str(item_id), "no_vote")],
                    "what_would_change_minds": rng.sample(texts["what_would_change_minds"], k=1),
                }
                for item_id in meta["agenda_item_ids"]
            ],
            "disagreements": texts["disagreement"] if against else [],
            "dissents": [
                {"profile_id": pid, "text": "[Demo] Mantiene su oposición por el riesgo señalado."}
                for pid in against
            ],
            "tasks": [{"description": t, "owner": "", "due_date": None} for t in texts["task"]],
            "assumptions_to_check": texts["assumption"],
            "final_proposal": " / ".join(meta.get("proposals", {}).values()),
        }
