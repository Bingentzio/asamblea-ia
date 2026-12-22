"""Demo connection: sample answers, no account and no cost.

Results are always flagged with ``is_demo=True`` so the interface can say so.
The answer is chosen deterministically from the task and the speaker, so the
same review gives the same demo debate every time (useful for tests).
"""

from __future__ import annotations

import hashlib
from importlib import resources

import yaml

from asamblea.engine.connections.base import CompletionRequest, CompletionResult

DEMO_MODEL = "demo"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class DemoProvider:
    kind = "demo"

    def __init__(self, samples: dict[str, list[str]] | None = None) -> None:
        if samples is None:
            raw = (resources.files("asamblea.engine.connections") / "demo_samples.yaml").read_text(
                encoding="utf-8"
            )
            samples = yaml.safe_load(raw)
        if "default" not in samples:
            raise ValueError("Demo samples need a 'default' entry")
        self.samples = samples

    def complete(self, request: CompletionRequest) -> CompletionResult:
        options = self.samples.get(request.task) or self.samples["default"]
        key = f"{request.task}|{request.speaker_id or ''}|{request.prompt}".encode()
        index = int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % len(options)
        text = options[index].strip()
        return CompletionResult(
            text=text,
            model=DEMO_MODEL,
            is_demo=True,
            input_tokens=_estimate_tokens(request.system + request.prompt),
            output_tokens=_estimate_tokens(text),
            cost=None,
        )
