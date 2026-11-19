"""Worker jobs. Each job is small, idempotent and safe to run again after a failure."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from datetime import timedelta
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.base import PlatformAdapter, SourceFormatError
from observatory.analysis.engine import run_analysis
from observatory.catalog.schema import CheckSpec
from observatory.http.client import FetchError
from observatory.monitoring.runner import SyntheticRunner
from observatory.services.catalog_sync import sync_catalog
from observatory.services.heartbeats import record_job_run
from observatory.services.measurements import store_results
from observatory.services.official_ingest import apply_official_snapshot, record_poll_failure
from observatory.services.probes import ProbeIdentity, ensure_embedded_probe
from observatory.services.retention import apply_retention
from observatory.services.rollups import refresh_rollups
from observatory.timeutils import utcnow
from observatory.worker.context import WorkerContext
from observatory.worker.scheduler import JobRun, JobSpec, RunRecorder, spread_delays

logger = logging.getLogger(__name__)


def database_recorder(session_factory: async_sessionmaker[AsyncSession]) -> RunRecorder:
    async def record(run: JobRun) -> None:
        async with session_factory() as session, session.begin():
            await record_job_run(
                session,
                name=run.job.name,
                expected_interval_seconds=run.job.interval_seconds,
                started_at=run.started_at,
                finished_at=run.finished_at,
                duration_ms=run.duration_ms,
                error=run.error,
            )

    return record


async def prepare(ctx: WorkerContext) -> ProbeIdentity | None:
    """Synchronise the catalog and register the embedded probe (if enabled)."""
    async with ctx.session_factory() as session, session.begin():
        await sync_catalog(session, ctx.adapters, ctx.catalog)
        probe = await ensure_embedded_probe(session, ctx.settings)
    if probe is not None:
        logger.info("embedded_probe_ready", extra={"probe": probe.id, "region": probe.region_id})
    return probe


async def poll_official_source(ctx: WorkerContext, adapter: PlatformAdapter) -> None:
    started_at = utcnow()
    try:
        snapshot = await adapter.fetch_official(
            ctx.official_http, now=started_at, request_timeout=ctx.settings.official_timeout_seconds
        )
    except (FetchError, SourceFormatError) as exc:
        fetch_error = exc if isinstance(exc, FetchError) else None
        message = fetch_error.message if fetch_error else str(exc)
        async with ctx.session_factory() as session, session.begin():
            await record_poll_failure(
                session,
                adapter.platform_id,
                started_at=started_at,
                finished_at=utcnow(),
                error=message,
                http_status=fetch_error.status_code if fetch_error else None,
                attempts=fetch_error.attempts if fetch_error else 1,
                duration_ms=fetch_error.duration_ms if fetch_error else 0.0,
            )
        logger.warning(
            "official_poll_failed", extra={"platform": adapter.platform_id, "error": message}
        )
        raise

    async with ctx.session_factory() as session, session.begin():
        stats = await apply_official_snapshot(
            session, adapter.platform_id, snapshot, started_at=started_at
        )
    logger.info(
        "official_poll_completed",
        extra={
            "platform": adapter.platform_id,
            "status": snapshot.status.value,
            "components": stats.components,
            "status_changes": stats.status_changes,
            "incidents": stats.incidents,
            "incidents_closed": stats.incidents_closed,
            "updates_added": stats.updates_added,
            "partial_errors": len(snapshot.partial_errors),
            "duration_ms": round(snapshot.duration_ms, 1),
        },
    )


async def run_synthetic_check(
    ctx: WorkerContext,
    runner: SyntheticRunner,
    semaphore: asyncio.Semaphore,
    probe: ProbeIdentity,
    spec: CheckSpec,
) -> None:
    async with semaphore:
        result = await runner.run(spec)
    oldest = utcnow() - timedelta(days=ctx.settings.raw_retention_days)
    async with ctx.session_factory() as session, session.begin():
        report = await store_results(session, probe, [result], oldest_accepted=oldest)
    if report.rejected:
        raise RuntimeError(f"measurement rejected: {report.rejected[0][1]}")
    log = logger.info if result.outcome.is_success else logger.warning
    log(
        "synthetic_check_completed",
        extra={
            "check": spec.id,
            "probe": probe.id,
            "region": probe.region_id,
            "outcome": result.outcome.value,
            "http_status": result.http_status,
            "total_ms": result.total_ms,
            "error_type": result.error_type,
        },
    )


async def run_rollups(ctx: WorkerContext) -> None:
    async with ctx.session_factory() as session, session.begin():
        report = await refresh_rollups(
            session, now=utcnow(), raw_retention_days=ctx.settings.raw_retention_days
        )
    logger.info(
        "rollups_refreshed",
        extra={
            "start": report.window.start.isoformat(),
            "end": report.window.end.isoformat(),
            "rows": report.rows_written,
        },
    )


async def run_retention(ctx: WorkerContext) -> None:
    report = await apply_retention(ctx.session_factory, ctx.settings, now=utcnow())
    logger.info("retention_applied", extra={"deleted": report.deleted})


async def run_analysis_job(ctx: WorkerContext) -> None:
    report = await run_analysis(ctx.session_factory, ctx.settings, now=utcnow())
    logger.info("analysis_completed", extra=asdict(report))


def build_jobs(ctx: WorkerContext, probe: ProbeIdentity | None) -> list[JobSpec]:
    settings = ctx.settings
    jobs: list[JobSpec] = []
    for adapter in ctx.adapters.values():
        if adapter.has_official_source:
            jobs.append(
                JobSpec(
                    name=f"official:{adapter.platform_id}",
                    interval_seconds=settings.official_poll_interval_seconds,
                    run=partial(poll_official_source, ctx, adapter),
                    timeout_seconds=settings.official_poll_interval_seconds * 2,
                )
            )

    if probe is not None:
        runner = SyntheticRunner(
            ctx.synthetic_client,
            ctx.limiter,
            max_body_bytes=settings.synthetic_max_body_bytes,
            retries=settings.synthetic_retries,
        )
        semaphore = asyncio.Semaphore(settings.synthetic_concurrency)
        specs = ctx.catalog.enabled_specs()
        for spec, delay in zip(
            specs, spread_delays(len(specs), settings.synthetic_interval_seconds), strict=True
        ):
            jobs.append(
                JobSpec(
                    name=f"synthetic:{spec.id}",
                    interval_seconds=max(
                        spec.interval_seconds, settings.synthetic_interval_seconds
                    ),
                    run=partial(run_synthetic_check, ctx, runner, semaphore, probe, spec),
                    initial_delay_seconds=delay,
                    timeout_seconds=spec.timeout_seconds * (settings.synthetic_retries + 1) + 30,
                )
            )
    jobs.append(
        JobSpec(
            name="analysis",
            interval_seconds=settings.analysis_interval_seconds,
            run=partial(run_analysis_job, ctx),
            timeout_seconds=settings.analysis_interval_seconds * 2,
        )
    )
    jobs.append(
        JobSpec(
            name="rollup",
            interval_seconds=settings.rollup_interval_seconds,
            run=partial(run_rollups, ctx),
            timeout_seconds=settings.rollup_interval_seconds * 2,
        )
    )
    jobs.append(
        JobSpec(
            name="retention",
            interval_seconds=settings.retention_interval_seconds,
            run=partial(run_retention, ctx),
            timeout_seconds=settings.retention_interval_seconds * 2,
        )
    )
    return jobs
