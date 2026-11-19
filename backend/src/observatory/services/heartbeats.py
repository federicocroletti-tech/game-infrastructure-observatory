"""Job heartbeats: the health endpoint uses them to detect a stopped or failing worker."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.db.models import JobHeartbeat


async def record_job_run(
    session: AsyncSession,
    *,
    name: str,
    expected_interval_seconds: int,
    started_at: datetime,
    finished_at: datetime,
    duration_ms: float,
    error: str | None,
) -> None:
    failed = error is not None
    statement = pg_insert(JobHeartbeat).values(
        name=name,
        expected_interval_seconds=expected_interval_seconds,
        last_started_at=started_at,
        last_finished_at=finished_at,
        last_success_at=None if failed else finished_at,
        last_duration_ms=duration_ms,
        last_error=error,
        run_count=1,
        failure_count=int(failed),
    )
    excluded = statement.excluded
    statement = statement.on_conflict_do_update(
        index_elements=[JobHeartbeat.name],
        set_={
            "expected_interval_seconds": excluded.expected_interval_seconds,
            "last_started_at": excluded.last_started_at,
            "last_finished_at": excluded.last_finished_at,
            "last_success_at": func.coalesce(
                excluded.last_success_at, JobHeartbeat.last_success_at
            ),
            "last_duration_ms": excluded.last_duration_ms,
            "last_error": excluded.last_error,
            "run_count": JobHeartbeat.run_count + 1,
            "failure_count": JobHeartbeat.failure_count + excluded.failure_count,
            "updated_at": func.now(),
        },
    )
    await session.execute(statement)


async def list_heartbeats(session: AsyncSession) -> list[JobHeartbeat]:
    return list(await session.scalars(select(JobHeartbeat).order_by(JobHeartbeat.name)))
