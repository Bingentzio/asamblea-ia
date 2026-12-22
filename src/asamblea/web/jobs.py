"""Runs reviews in the background and streams their events to the browser.

* ``ReviewJobs`` runs each review in its own thread with its own database
  connection. A review can only run once at a time: launching it again while
  it runs does nothing, so no call is ever made twice.
* ``EventBroker`` passes the runner's events (from that thread) to every open
  live view (SSE, in the server's event loop).
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from asamblea.engine.connections import get_connection, provider_for
from asamblea.engine.connections.base import (
    CompletionRequest,
    CompletionResult,
    ConnectionNotAvailable,
    Provider,
)
from asamblea.engine.db import connect
from asamblea.engine.runner import Event, ReviewRunner

log = logging.getLogger(__name__)


class ReviewBusy(RuntimeError):
    """The review is running; the person has to wait for the turn to end."""


def mark_failed(db_path: Path, review_id: int, reason: str) -> None:
    """Mark a review as interrupted if it still says it is running."""
    try:
        conn = connect(db_path)
        try:
            conn.execute(
                "UPDATE review SET status = 'interrupted', stop_reason = ?"
                " WHERE id = ? AND status IN ('convened', 'running')",
                (reason, review_id),
            )
        finally:
            conn.close()
    except sqlite3.Error:
        log.exception("Could not mark review %s as interrupted", review_id)


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: dict[int, set[asyncio.Queue]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def subscribe(self, review_id: int) -> asyncio.Queue:
        """Called from the event loop by each live view."""
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subscribers.setdefault(review_id, set()).add(queue)
        return queue

    def unsubscribe(self, review_id: int, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.get(review_id, set()).discard(queue)

    def publish(self, event: Event) -> None:
        """Safe to call from any thread."""
        with self._lock:
            queues = list(self._subscribers.get(event["review_id"], ()))
        if self._loop is None:
            return
        for queue in queues:
            try:
                self._loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                # The server is closing and its loop is gone. Announcing is optional;
                # it must never stop the review.
                return


class PacedProvider:
    """Waits a little before each demo answer, so the live debate can be followed."""

    def __init__(self, inner: Provider, delay: float) -> None:
        self.inner = inner
        self.kind = inner.kind
        self.delay = delay

    def complete(self, request: CompletionRequest) -> CompletionResult:
        time.sleep(self.delay)
        return self.inner.complete(request)


class ReviewJobs:
    def __init__(self, db_path: Path, broker: EventBroker, demo_delay: float = 0.0) -> None:
        self.db_path = db_path
        self.broker = broker
        self.demo_delay = demo_delay
        self._threads: dict[int, threading.Thread] = {}
        self._lock = threading.Lock()

    def is_running(self, review_id: int) -> bool:
        return review_id in self._threads

    def start(self, review_id: int) -> bool:
        """Advance the review in the background. False if it is already running."""
        with self._lock:
            if self.is_running(review_id):
                return False
            thread = threading.Thread(
                target=self._run, args=(review_id,), name=f"review-{review_id}", daemon=True
            )
            self._threads[review_id] = thread
            thread.start()
        return True

    @contextmanager
    def idle(self, review_id: int) -> Iterator[None]:
        """Hold the review still: it is not running and cannot start until the block ends.

        Raises ReviewBusy if it is running now.
        """
        with self._lock:
            if self.is_running(review_id):
                raise ReviewBusy(review_id)
            yield

    def wait(self, review_id: int, timeout: float | None = None) -> None:
        """Block until the review stops running (used by tests and on shutdown)."""
        with self._lock:
            thread = self._threads.get(review_id)
        if thread is not None:
            thread.join(timeout)

    def _run(self, review_id: int) -> None:
        status = "interrupted"
        conn = connect(self.db_path)
        try:
            runner = ReviewRunner(conn, self._provider(conn, review_id), on_event=self.broker.publish)
            status = runner.run(review_id).status
        except Exception as error:
            # Usually the runner has already marked the review as interrupted. If it failed
            # before it could (the database was locked, say), mark it here.
            log.exception("Review %s failed", review_id)
            mark_failed(self.db_path, review_id, f"internal_error: {type(error).__name__}")
        finally:
            conn.close()
            # Forget the thread before announcing the stop: whoever reacts to "stopped"
            # must already see the review as not running.
            with self._lock:
                self._threads.pop(review_id, None)
            self.broker.publish({"type": "stopped", "review_id": review_id, "status": status})

    def _provider(self, conn: sqlite3.Connection, review_id: int) -> Provider | None:
        row = conn.execute("SELECT connection_id FROM review WHERE id = ?", (review_id,)).fetchone()
        if row is None or row["connection_id"] is None:
            return None  # The runner reports the missing connection.
        try:
            provider = provider_for(get_connection(conn, row["connection_id"]))
        except (LookupError, ConnectionNotAvailable):
            return None  # The runner tries again and records why it cannot run.
        if provider.kind == "demo" and self.demo_delay > 0:
            return PacedProvider(provider, self.demo_delay)
        return provider
