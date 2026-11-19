"""Minimal periodic scheduler: fixed rate, no burst catch-up, every run can be recorded."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from observatory.http.errors import describe
from observatory.timeutils import utcnow

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobSpec:
    name: str
    interval_seconds: int
    run: Callable[[], Awaitable[None]]
    initial_delay_seconds: float = 0.0
    timeout_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class JobRun:
    job: JobSpec
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    error: str | None


RunRecorder = Callable[[JobRun], Awaitable[None]]


class JobRunner:
    def __init__(self, recorder: RunRecorder | None = None) -> None:
        self._recorder = recorder

    async def run_once(self, job: JobSpec) -> bool:
        started_at = utcnow()
        started = time.perf_counter()
        error: str | None = None
        try:
            async with asyncio.timeout(job.timeout_seconds or job.interval_seconds):
                await job.run()
        except TimeoutError:
            error = "job exceeded its time budget"
            logger.error("job_timeout", extra={"job": job.name})
        except Exception as exc:
            error = describe(exc, limit=2000)
            logger.exception("job_failed", extra={"job": job.name})
        run = JobRun(
            job=job,
            started_at=started_at,
            finished_at=utcnow(),
            duration_ms=(time.perf_counter() - started) * 1000,
            error=error,
        )
        if self._recorder is not None:
            try:
                await self._recorder(run)
            except Exception:
                logger.exception("job_run_record_failed", extra={"job": job.name})
        return error is None

    async def run_forever(self, job: JobSpec, stop: asyncio.Event) -> None:
        if job.initial_delay_seconds > 0 and await wait_or_stop(stop, job.initial_delay_seconds):
            return
        loop = asyncio.get_running_loop()
        next_run = loop.time()
        while not stop.is_set():
            await self.run_once(job)
            next_run += job.interval_seconds
            now = loop.time()
            if next_run <= now:
                # Overran the interval: skip the missed slots instead of bursting.
                next_run = now + job.interval_seconds
            if await wait_or_stop(stop, next_run - now):
                return


async def wait_or_stop(stop: asyncio.Event, seconds: float) -> bool:
    """Sleep up to ``seconds``; return True if ``stop`` was set meanwhile."""
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except TimeoutError:
        return False
    return True


async def run_all_forever(runner: JobRunner, jobs: Sequence[JobSpec], stop: asyncio.Event) -> None:
    async with asyncio.TaskGroup() as group:
        for job in jobs:
            group.create_task(runner.run_forever(job, stop), name=job.name)


def spread_delays(count: int, interval_seconds: float) -> list[float]:
    """Evenly spaced start offsets so that periodic checks never fire in a burst."""
    if count <= 0:
        return []
    return [interval_seconds * index / count for index in range(count)]
