"""Interface texts, kept in a single file per language so they can be translated."""

from __future__ import annotations

from functools import cache
from importlib import resources

import yaml

DEFAULT_LANGUAGE = "es"


@cache
def load_texts(language: str = DEFAULT_LANGUAGE) -> dict:
    raw = (resources.files(__name__) / f"{language}.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(raw)


def text(key: str, language: str = DEFAULT_LANGUAGE, **values: object) -> str:
    """Look up a dotted key such as ``"errors.bad_host"`` and fill in ``{placeholders}``."""
    node: object = load_texts(language)
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(f"Missing interface text: {key}")
        node = node[part]
    if not isinstance(node, str):
        raise KeyError(f"Interface text {key} is a group, not a text")
    return node.format(**values) if values else node
