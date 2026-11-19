from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.db.models import MetricMeasurement, MetricRollupHourly, SourcePoll
from observatory.domain.enums import CheckOutcome, ComponentCategory
from observatory.services import retention
from observatory.services.metrics_query import MetricsQuery, MetricsService
from observatory.services.retention import apply_retention
from observatory.services.rollups import refresh_rollups
from observatory.timeutils import utcnow
from tests.factories import add_samples, make_settings, seed_catalog

pytestmark = [pytest.mark.anyio, pytest.mark.db]
CHECK = "epic-games.web"
Out = CheckOutcome


def complete_hour(hours_ago: int) -> datetime:
    current = utcnow().replace(minute=0, second=0, microsecond=0)
    return current - timedelta(hours=hours_ago)


async def refresh(factory: async_sessionmaker[AsyncSession], now: datetime, days: int = 14) -> int:
    async with factory() as session, session.begin():
        report = await refresh_rollups(session, now=now, raw_retention_days=days)
    return report.rows_written


async def count_rows(factory: async_sessionmaker[AsyncSession], model: type[object]) -> int:
    async with factory() as session:
        return int(await session.scalar(select(func.count()).select_from(model)) or 0)


async def test_hourly_rollup_counts_outcomes_and_latency_of_successes(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await seed_catalog(session_factory)
    hour = complete_hour(3)
    await add_samples(
        session_factory,
        CHECK,
        [
            (Out.SUCCESS, 100.0, hour + timedelta(minutes=5)),
            (Out.SUCCESS, 200.0, hour + timedelta(minutes=10)),
            (Out.SUCCESS, 300.0, hour + timedelta(minutes=15)),
            (Out.HTTP_ERROR, None, hour + timedelta(minutes=20)),
            (Out.TIMEOUT, None, hour + timedelta(minutes=25)),
            (Out.BLOCKED, None, hour + timedelta(minutes=30)),
        ],
    )
    assert await refresh(session_factory, hour + timedelta(hours=2)) == 1

    async with session_factory() as session:
        row = (await session.scalars(select(MetricRollupHourly))).one()
    assert row.bucket_start == hour
    assert (row.sample_count, row.success_count, row.failure_count, row.inconclusive_count) == (
        6,
        3,
        2,
        1,
    )
    assert row.outcome_counts == {"success": 3, "http_error": 1, "timeout": 1, "blocked": 1}
    assert row.latency_sample_count == 3
    assert row.latency_avg_ms == pytest.approx(200.0)
    assert row.latency_p50_ms == pytest.approx(200.0)
    assert row.latency_p95_ms == pytest.approx(290.0)
    assert row.latency_max_ms == pytest.approx(300.0)


async def test_rerunning_overwrites_the_hour_and_absorbs_late_measurements(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await seed_catalog(session_factory)
    hour = complete_hour(3)
    await add_samples(
        session_factory,
        CHECK,
        [
            (Out.SUCCESS, 100.0, hour + timedelta(minutes=5)),
            (Out.HTTP_ERROR, None, hour + timedelta(minutes=10)),
        ],
    )
    await refresh(session_factory, hour + timedelta(hours=2))
    await refresh(session_factory, hour + timedelta(hours=2, minutes=5))
    # A remote probe delivers a sample of the same hour after the hour was aggregated.
    await add_samples(session_factory, CHECK, [(Out.SUCCESS, 500.0, hour + timedelta(minutes=50))])
    await refresh(session_factory, hour + timedelta(hours=2, minutes=10))

    async with session_factory() as session:
        rows = (await session.scalars(select(MetricRollupHourly))).all()
    assert len(rows) == 1
    assert (rows[0].sample_count, rows[0].success_count, rows[0].latency_max_ms) == (3, 2, 500.0)


async def test_long_range_metrics_read_rollups_and_match_raw_availability(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await seed_catalog(session_factory)
    hour = complete_hour(3)
    await add_samples(
        session_factory,
        CHECK,
        [
            (Out.SUCCESS, 100.0, hour + timedelta(minutes=5)),
            (Out.SUCCESS, 120.0, hour + timedelta(minutes=10)),
            (Out.SUCCESS, 140.0, hour + timedelta(minutes=15)),
            (Out.HTTP_ERROR, None, hour + timedelta(minutes=20)),
            (Out.BLOCKED, None, hour + timedelta(minutes=25)),
        ],
    )
    await refresh(session_factory, hour + timedelta(hours=2))

    # Seen 30 days later the range is beyond the raw retention, so the rollups must answer.
    query = MetricsQuery(
        start=hour, end=hour + timedelta(hours=1), group_by="check", bucket_seconds=3600
    )
    async with session_factory() as session:
        response = await MetricsService(
            session, raw_retention_days=14, now=hour + timedelta(days=30)
        ).availability(query)
    assert response.meta.source == "hourly_rollup"
    summary = response.series[0].summary
    assert (summary.success, summary.failure, summary.inconclusive) == (3, 1, 1)
    assert summary.availability_pct == pytest.approx(75.0)


async def test_retention_deletes_expired_rows_in_batches_and_keeps_recent_ones(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    await seed_catalog(session_factory)
    monkeypatch.setattr(retention, "BATCH_SIZE", 2)
    now = utcnow()
    expired_hour = (now - timedelta(days=20)).replace(minute=0, second=0, microsecond=0)
    await add_samples(
        session_factory,
        CHECK,
        [(Out.SUCCESS, 100.0, expired_hour + timedelta(minutes=minute)) for minute in (1, 2, 3)]
        + [(Out.SUCCESS, 120.0, now - timedelta(days=1))],
    )
    await refresh(session_factory, expired_hour + timedelta(hours=2), days=30)
    async with session_factory() as session, session.begin():
        session.add(
            MetricRollupHourly(
                bucket_start=now - timedelta(days=400),
                check_id=CHECK,
                platform_id="epic-games",
                category=ComponentCategory.WEB,
                probe_id="local-1",
                region_id="europe",
                sample_count=1,
                success_count=1,
                failure_count=0,
                inconclusive_count=0,
            )
        )
        session.add(
            SourcePoll(
                platform_id="epic-games",
                started_at=expired_hour,
                finished_at=expired_hour + timedelta(seconds=1),
                success=True,
                http_status=200,
                duration_ms=1000.0,
            )
        )
        session.add(
            SourcePoll(
                platform_id="epic-games",
                started_at=now - timedelta(days=1),
                finished_at=now - timedelta(days=1) + timedelta(seconds=1),
                success=True,
                http_status=200,
                duration_ms=900.0,
            )
        )

    report = await apply_retention(session_factory, make_settings(), now=now)

    assert report.deleted == {
        "metric_measurements": 3,
        "metric_rollups_hourly": 1,
        "source_polls": 1,
        "analysis_results": 0,
    }
    assert await count_rows(session_factory, MetricMeasurement) == 1
    assert await count_rows(session_factory, MetricRollupHourly) == 1
    assert await count_rows(session_factory, SourcePoll) == 1
