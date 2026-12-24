"""Runs each review in the background, one thread per review.

The life of a review here:

1. ``start`` launches a thread, unless the review is already running: a review
   never runs twice at once, so no call to the model is ever repeated.
2. The thread opens its own database connection and lets the runner advance
   the review as far as it can. The runner's events go to the pages (``events``).
3. If anything fails, the review is marked as interrupted, so it never looks
   as if it were still running. The person can resume it later.
4. At the end the thread is forgotten first and the stop announced after:
   whoever reacts to "stopped" already sees the review as not running.

What the person does between rounds happens inside ``idle``: meanwhile the
review cannot start.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from asamblea.engine import questions
from asamblea.engine.connections import get_connection, provider_for
from asamblea.engine.connections.base import (
    CompletionRequest,
    CompletionResult,
    Provider,
)
from asamblea.engine.db import connect
from asamblea.engine.reviews import mark_interrupted
from asamblea.engine.runner import ReviewRunner
from asamblea.web.events import EventBroker

log = logging.getLogger(__name__)


class ReviewBusy(RuntimeError):
    """The review is running; the person has to wait for the turn to end."""


class ReviewJobs:
    def __init__(self, db_path: Path, broker: EventBroker, demo_delay: float = 0.0) -> None:
        self.db_path = db_path
        self.broker = broker
        self.demo_delay = demo_delay
        self._threads: dict[int, threading.Thread] = {}
        self._questions: dict[int, threading.Thread] = {}
        self._asked_about: dict[int, int] = {}  # question id -> its review
        self._stopping: set[int] = set()  # Reviews the person asked to stop.
        self._lock = threading.Lock()  # Guards _threads: starting and stopping never overlap.

    def is_running(self, review_id: int) -> bool:
        return review_id in self._threads

    def is_stopping(self, review_id: int) -> bool:
        return review_id in self._stopping

    def request_stop(self, review_id: int) -> bool:
        """Ask a running review to stop before its next call. The call in progress
        ends and is kept: nothing paid for is thrown away. False if it is not running."""
        with self._lock:
            if not self.is_running(review_id):
                return False
            self._stopping.add(review_id)
        return True

    def start(self, review_id: int) -> bool:
        """Advance the review in the background. False if it is already running."""
        with self._lock:
            if self.is_running(review_id):
                return False
            self._start_held(review_id)
        return True

    def create_and_start(self, create: Callable[[], int]) -> int:
        """Create a review and start it, as one step for idle(): deleting its project
        either sees it running, or happens before and the review is never created."""
        with self._lock:
            review_id = create()
            self._start_held(review_id)
        return review_id

    def _start_held(self, review_id: int) -> None:
        """Start the thread; the caller holds the lock."""
        thread = threading.Thread(
            target=self._run, args=(review_id,), name=f"review-{review_id}", daemon=True
        )
        self._threads[review_id] = thread
        thread.start()

    def _run(self, review_id: int) -> None:
        status = "interrupted"
        try:
            conn = connect(self.db_path)
            try:
                runner = ReviewRunner(
                    conn, on_event=self.broker.publish, wrap_provider=self._paced,
                    should_stop=self.is_stopping,
                )
                status = runner.run(review_id).status
            finally:
                conn.close()
        except Exception as error:
            # Usually the runner has marked the review already. Not if it failed before
            # it could (the database was locked, say): then it is done here.
            log.exception("Review %s failed", review_id)
            self._mark_interrupted(review_id, f"internal_error: {type(error).__name__}")
        finally:
            with self._lock:
                del self._threads[review_id]
                self._stopping.discard(review_id)
            self.broker.publish({"type": "stopped", "review_id": review_id, "status": status})

    @contextmanager
    def idle(
        self, review_ids: int | Callable[[], Iterable[int]], no_questions: bool = False
    ) -> Iterator[None]:
        """Hold reviews still: none is running and none can start until the block ends.

        review_ids is one review, or a function that lists them; it is called once
        the lock is held, so a review created just before cannot slip through.
        Raises ReviewBusy if one of them is running now. While held, starting any
        review waits, so keep the block short. ``no_questions``: a question about one
        of them being answered counts as busy too; it is for deleting them.
        """
        with self._lock:
            asked = set(self._asked_about.values()) if no_questions else set()
            for review_id in [review_ids] if isinstance(review_ids, int) else review_ids():
                if self.is_running(review_id) or review_id in asked:
                    raise ReviewBusy(review_id)
            yield

    def ask(self, question_id: int, review_id: int) -> None:
        """Answer a stored question in the background (ruegos y preguntas)."""
        thread = threading.Thread(
            target=self._answer, args=(question_id,), name=f"question-{question_id}", daemon=True
        )
        with self._lock:
            self._questions[question_id] = thread
            self._asked_about[question_id] = review_id
        thread.start()

    def _answer(self, question_id: int) -> None:
        review_id = None
        try:
            conn = connect(self.db_path)
            try:
                review_id = conn.execute(
                    "SELECT review_id FROM review_question WHERE id = ?", (question_id,)
                ).fetchone()[0]
                connection_id = conn.execute(
                    "SELECT connection_id FROM review WHERE id = ?", (review_id,)
                ).fetchone()[0]
                provider = self._paced(provider_for(get_connection(conn, connection_id)))
                questions.answer_question(conn, provider, question_id)
            finally:
                conn.close()
        except Exception as error:
            # answer_question marks what it can; anything else (no connection) is marked here.
            log.warning("Question %s failed: %s", question_id, error)
            try:
                conn = connect(self.db_path)
                try:
                    conn.execute(
                        "UPDATE review_question SET status = 'failed', error = ?"
                        " WHERE id = ? AND status = 'pending'",
                        (str(error)[:500] or type(error).__name__, question_id),
                    )
                    conn.commit()
                finally:
                    conn.close()
            except sqlite3.Error:
                log.exception("Could not mark question %s as failed", question_id)
        finally:
            with self._lock:
                self._questions.pop(question_id, None)
                self._asked_about.pop(question_id, None)

    def wait_question(self, question_id: int, timeout: float | None = None) -> None:
        """Block until the question is answered (used by tests)."""
        with self._lock:
            thread = self._questions.get(question_id)
        if thread is not None:
            thread.join(timeout)

    def wait(self, review_id: int, timeout: float | None = None) -> None:
        """Block until the review stops running (used by tests)."""
        with self._lock:
            thread = self._threads.get(review_id)
        if thread is not None:
            thread.join(timeout)

    # --- helpers ------------------------------------------------------------------------

    def _paced(self, provider: Provider) -> Provider:
        """The demo answers at once: pace it so the debate can be followed on screen."""
        if provider.kind == "demo" and self.demo_delay > 0:
            return PacedProvider(provider, self.demo_delay)
        return provider

    def _mark_interrupted(self, review_id: int, reason: str) -> None:
        try:
            conn = connect(self.db_path)
            try:
                mark_interrupted(conn, [review_id], reason)
            finally:
                conn.close()
        except sqlite3.Error:
            log.exception("Could not mark review %s as interrupted", review_id)


class PacedProvider:
    """Waits a little before each demo answer, so the live debate can be followed."""

    def __init__(self, inner: Provider, delay: float) -> None:
        self.inner = inner
        self.kind = inner.kind
        self.delay = delay

    def complete(self, request: CompletionRequest) -> CompletionResult:
        time.sleep(self.delay)
        return self.inner.complete(request)
