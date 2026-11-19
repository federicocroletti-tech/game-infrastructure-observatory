"""Hourly rollups of synthetic measurements: long-term metrics without keeping every sample.

A rollup row aggregates one check and one probe over one complete hour. Remote probes deliver
their measurements with a delay, so the most recent hours are aggregated again on every run: the
statement overwrites the row of an hour it already wrote, so running it repeatedly is harmless.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import String, func, literal, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from observatory.db.models import MetricMeasurement, MetricRollupHourly
from observatory.domain.enums import FAILURE_OUTCOMES, INCONCLUSIVE_OUTCOMES, CheckOutcome

LATE_ARRIVAL_WINDOW = timedelta(hours=3)


@dataclass(frozen=True, slots=True)
class RollupWindow:
    """Whole hours to aggregate, half-open: ``[start, end)``."""

    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class RollupReport:
    window: RollupWindow
    rows_written: int


def rollup_window(
    *, now: datetime, latest_bucket: datetime | None, raw_retention_days: int
) -> RollupWindow:
    """Choose the hours to aggregate on this run.

    Only complete hours are aggregated: ``end`` is the current hour, which is excluded. The window
    always reaches back over the late-arrival period and, after a downtime, resumes from the latest
    aggregated hour. It never goes beyond the raw retention, because older samples no longer exist.
    """
    end = _hour_floor(now)
    oldest_raw = _hour_floor(now - timedelta(days=raw_retention_days))
    if latest_bucket is None:
        return RollupWindow(start=oldest_raw, end=end)
    resume = min(end - LATE_ARRIVAL_WINDOW, latest_bucket)
    return RollupWindow(start=max(oldest_raw, resume), end=end)


async def refresh_rollups(
    session: AsyncSession, *, now: datetime, raw_retention_days: int
) -> RollupReport:
    latest = await session.scalar(select(func.max(MetricRollupHourly.bucket_start)))
    window = rollup_window(now=now, latest_bucket=latest, raw_retention_days=raw_retention_days)
    if window.start >= window.end:
        return RollupReport(window=window, rows_written=0)
    return RollupReport(window=window, rows_written=await _aggregate(session, window))


async def _aggregate(session: AsyncSession, window: RollupWindow) -> int:
    m = MetricMeasurement
    bucket = func.date_trunc("hour", m.measured_at)
    dimensions = (m.check_id, m.platform_id, m.category, m.probe_id, m.region_id)
    successful = m.success.is_(True)
    # Latency statistics use successful samples only: a failure has no meaningful duration.
    values: dict[str, ColumnElement[Any]] = {
        "sample_count": func.count(),
        "success_count": func.count().filter(m.outcome == CheckOutcome.SUCCESS),
        "failure_count": func.count().filter(m.outcome.in_(FAILURE_OUTCOMES)),
        "inconclusive_count": func.count().filter(m.outcome.in_(INCONCLUSIVE_OUTCOMES)),
        "outcome_counts": _outcome_counts(),
        "latency_sample_count": func.count(m.total_ms).filter(successful),
        "latency_avg_ms": func.avg(m.total_ms).filter(successful),
        "latency_p50_ms": func.percentile_cont(0.5).within_group(m.total_ms).filter(successful),
        "latency_p95_ms": func.percentile_cont(0.95).within_group(m.total_ms).filter(successful),
        "latency_max_ms": func.max(m.total_ms).filter(successful),
    }
    names = [
        "bucket_start",
        "check_id",
        "platform_id",
        "category",
        "probe_id",
        "region_id",
        *values,
    ]
    source = (
        select(bucket, *dimensions, *values.values())
        .where(m.measured_at >= window.start, m.measured_at < window.end)
        .group_by(bucket, *dimensions)
    )
    statement = insert(MetricRollupHourly).from_select(names, source)
    overwritten = [*values, "platform_id", "category", "region_id"]
    upsert = statement.on_conflict_do_update(
        index_elements=["bucket_start", "check_id", "probe_id"],
        set_={name: statement.excluded[name] for name in overwritten} | {"updated_at": func.now()},
    )
    result = cast(CursorResult[Any], await session.execute(upsert))
    return int(result.rowcount)


def _outcome_counts() -> ColumnElement[Any]:
    """JSON object ``{outcome: count}``, with outcomes that never occurred left out."""
    m = MetricMeasurement
    pairs: list[ColumnElement[Any]] = []
    for outcome in CheckOutcome:
        pairs.append(sql_cast(literal(outcome.value), String))
        pairs.append(func.nullif(func.count().filter(m.outcome == outcome), 0))
    return func.jsonb_strip_nulls(func.jsonb_build_object(*pairs))


def _hour_floor(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)
