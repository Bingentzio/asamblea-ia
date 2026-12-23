"""Live events: from the thread that runs a review to every page following it.

The runner calls ``publish`` from its own thread. Each open live view (SSE, in
the server's event loop) has a queue, created by ``subscribe``.
"""

from __future__ import annotations

import asyncio
import threading

from asamblea.engine.runner import Event


class EventBroker:
    def __init__(self) -> None:
        self._queues: dict[int, set[asyncio.Queue]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def subscribe(self, review_id: int) -> asyncio.Queue:
        """A page starts following a review. Called from the event loop."""
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._queues.setdefault(review_id, set()).add(queue)
        return queue

    def unsubscribe(self, review_id: int, queue: asyncio.Queue) -> None:
        with self._lock:
            queues = self._queues.get(review_id)
            if queues is not None:
                queues.discard(queue)
                if not queues:
                    del self._queues[review_id]

    def publish(self, event: Event) -> None:
        """Pass an event to every page following its review. Safe from any thread.

        Announcing is a courtesy to the pages: it never fails, so it can never stop a review.
        """
        with self._lock:
            queues = list(self._queues.get(event["review_id"], ()))
        if self._loop is None:
            return
        for queue in queues:
            try:
                self._loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                return  # The server is closing and its loop is gone.
