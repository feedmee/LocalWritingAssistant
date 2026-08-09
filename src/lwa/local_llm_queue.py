"""Strict FIFO coordination for every request sent to LWA's local LLM."""

import collections
import threading


class Cancelled(Exception):
    """A request cancelled before it acquired the shared local model."""


class LocalLlmCoordinator:
    """Serialize local model work without owning or restarting the server."""

    def __init__(self):
        self._condition = threading.Condition()
        self._tickets = collections.deque()
        self._next_ticket = 0
        self._active = False

    def pending_count(self):
        with self._condition:
            return len(self._tickets)

    def run(self, operation, should_stop=None):
        with self._condition:
            ticket = self._next_ticket
            self._next_ticket += 1
            self._tickets.append(ticket)
            while self._active or self._tickets[0] != ticket:
                if should_stop is not None and should_stop():
                    self._tickets.remove(ticket)
                    self._condition.notify_all()
                    raise Cancelled()
                self._condition.wait(0.05)
            if should_stop is not None and should_stop():
                self._tickets.popleft()
                self._condition.notify_all()
                raise Cancelled()
            self._tickets.popleft()
            self._active = True
        try:
            return operation()
        finally:
            with self._condition:
                self._active = False
                self._condition.notify_all()


coordinator = LocalLlmCoordinator()
