"""Retention: deletes data older than its configured horizon, in small batches.

Each batch runs in its own transaction, so a large cleanup never holds locks for long. Active
analysis findings are never removed: only resolved ones age out.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from observatory.config import Settings
from observatory.db.models import AnalysisResult, MetricMeasurement, MetricRollupHourly, SourcePoll

BATCH_SIZE = 5_000


@dataclass(frozen=True, slots=True)
class RetentionReport:
    deleted: dict[str, int]


async def apply_retention(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, *, now: datetime
) -> RetentionReport:
    def cutoff(days: int) -> datetime:
        return now - timedelta(days=days)

    deleted = {
        "metric_measurements": await _delete_in_batches(
            session_factory,
            MetricMeasurement,
            MetricMeasurement.measured_at < cutoff(settings.raw_retention_days),
        ),
        "metric_rollups_hourly": await _delete_in_batches(
            session_factory,
            MetricRollupHourly,
            MetricRollupHourly.bucket_start < cutoff(settings.rollup_retention_days),
        ),
        "source_polls": await _delete_in_batches(
            session_factory,
            SourcePoll,
            SourcePoll.started_at < cutoff(settings.source_poll_retention_days),
        ),
        "analysis_results": await _delete_in_batches(
            session_factory,
            AnalysisResult,
            AnalysisResult.resolved_at.is_not(None),
            AnalysisResult.resolved_at < cutoff(settings.analysis_retention_days),
        ),
    }
    return RetentionReport(deleted=deleted)


async def _delete_in_batches[
    M: (AnalysisResult, MetricMeasurement, MetricRollupHourly, SourcePoll)
](
    session_factory: async_sessionmaker[AsyncSession],
    model: type[M],
    *criteria: ColumnElement[bool],
) -> int:
    total = 0
    while True:
        expired = select(model.id).where(*criteria).limit(BATCH_SIZE)
        async with session_factory() as session, session.begin():
            result = await session.execute(
                delete(model)
                .where(model.id.in_(expired))
                .execution_options(synchronize_session=False)
            )
            deleted = int(cast(CursorResult[Any], result).rowcount)
        total += deleted
        if deleted < BATCH_SIZE:
            return total
