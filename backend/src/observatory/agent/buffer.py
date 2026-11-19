"""Bounded in-memory buffer of results waiting to be delivered to the central API."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Sequence

from observatory.monitoring.models import CheckResult

logger = logging.getLogger(__name__)


class MeasurementBuffer:
    def __init__(self, limit: int) -> None:
        self._items: deque[CheckResult] = deque()
        self._limit = limit
        self.dropped = 0

    def __len__(self) -> int:
        return len(self._items)

    def add(self, result: CheckResult) -> None:
        if len(self._items) >= self._limit:
            self._items.popleft()
            self.dropped += 1
            logger.warning(
                "agent_buffer_full_oldest_dropped",
                extra={"limit": self._limit, "dropped_total": self.dropped},
            )
        self._items.append(result)

    def take(self, count: int) -> list[CheckResult]:
        return [self._items.popleft() for _ in range(min(count, len(self._items)))]

    def restore(self, items: Sequence[CheckResult]) -> None:
        """Put back a batch that could not be delivered, keeping chronological order."""
        for item in reversed(items):
            if len(self._items) >= self._limit:
                self.dropped += 1
                continue
            self._items.appendleft(item)
