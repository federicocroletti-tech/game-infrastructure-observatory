"""Singleton guard: only one worker polls the platforms, however many replicas are started."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)

WORKER_LOCK_KEY = 7_311_853_001


class LockLostError(RuntimeError):
    pass


@asynccontextmanager
async def worker_singleton(
    engine: AsyncEngine, stop: asyncio.Event, *, retry_seconds: float = 15.0
) -> AsyncIterator[AsyncConnection | None]:
    """Hold a session-level advisory lock; yields None if ``stop`` is set while waiting."""
    connection = await engine.connect()
    try:
        connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        while True:
            acquired = (
                await connection.execute(
                    text("SELECT pg_try_advisory_lock(:key)"), {"key": WORKER_LOCK_KEY}
                )
            ).scalar_one()
            if acquired:
                logger.info("worker_lock_acquired")
                break
            logger.info("worker_standby", extra={"retry_s": retry_seconds})
            try:
                await asyncio.wait_for(stop.wait(), timeout=retry_seconds)
            except TimeoutError:
                continue
            yield None
            return
        yield connection
    finally:
        await connection.close()  # closing the session releases the advisory lock


async def keep_lock_alive(
    connection: AsyncConnection, stop: asyncio.Event, interval: float = 30.0
) -> None:
    """Fail fast if the lock connection dies (the lock would be silently lost)."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
            return
        except TimeoutError:
            pass
        try:
            await connection.execute(text("SELECT 1"))
        except Exception as exc:
            raise LockLostError("database connection holding the worker lock was lost") from exc
