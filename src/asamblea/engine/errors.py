"""What can go wrong that is not a fault of the app, in two kinds:

* ``NotFound``: what was asked for does not exist (the web answers 404).
* ``Conflict``: it cannot be done in this state, such as changing a built-in profile (409).
* ``UserError``: something the person can fix, such as a name in use or an empty field
  (the web answers 422 with the text ``errors.<area>.<code>``, filled with ``detail``).

The engine raises them; the web turns them into answers in one place (``web/app.py``).
"""

from __future__ import annotations


class NotFound(LookupError):
    text_key = "errors.not_found"


class Conflict(Exception):
    """It cannot be done now, or ever, in this state: the web answers 409 with ``text_key``."""

    text_key = "errors.conflict"


class UserError(ValueError):
    area = "general"  # The group of texts in es.yaml: errors.<area>.<code>.

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
