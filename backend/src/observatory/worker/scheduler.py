"""Minimal periodic scheduler: fixed rate, no burst catch-up, every run is recorded."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.http.errors import describe
from observatory.services.heartbeats import record_job_run
from observatory.timeutils import utcnow

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobSpec:
    name: str
    interval_seconds: int
    run: Callable[[], Awaitable[None]]
    initial_delay_seconds: float = 0.0
    timeout_seconds: float | None = None


class JobRunner:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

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
        duration_ms = (time.perf_counter() - started) * 1000
        try:
            async with self._session_factory() as session, session.begin():
                await record_job_run(
                    session,
                    name=job.name,
                    expected_interval_seconds=job.interval_seconds,
                    started_at=started_at,
                    finished_at=utcnow(),
                    duration_ms=duration_ms,
                    error=error,
                )
        except Exception:
            logger.exception("heartbeat_write_failed", extra={"job": job.name})
        return error is None

    async def run_forever(self, job: JobSpec, stop: asyncio.Event) -> None:
        if job.initial_delay_seconds > 0 and await _wait(stop, job.initial_delay_seconds):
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
            if await _wait(stop, next_run - now):
                return


async def _wait(stop: asyncio.Event, seconds: float) -> bool:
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
