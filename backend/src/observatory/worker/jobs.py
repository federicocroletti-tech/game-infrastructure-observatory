"""Worker jobs. Each job is small, idempotent and safe to run again after a failure."""

from __future__ import annotations

import logging
from functools import partial

from observatory.adapters.base import PlatformAdapter, SourceFormatError
from observatory.http.client import FetchError
from observatory.services.catalog_sync import sync_catalog
from observatory.services.official_ingest import apply_official_snapshot, record_poll_failure
from observatory.timeutils import utcnow
from observatory.worker.context import WorkerContext
from observatory.worker.scheduler import JobSpec

logger = logging.getLogger(__name__)


async def synchronise_catalog(ctx: WorkerContext) -> None:
    async with ctx.session_factory() as session, session.begin():
        await sync_catalog(session, ctx.adapters, ctx.catalog)


async def poll_official_source(ctx: WorkerContext, adapter: PlatformAdapter) -> None:
    started_at = utcnow()
    try:
        snapshot = await adapter.fetch_official(
            ctx.official_http, now=started_at, request_timeout=ctx.settings.official_timeout_seconds
        )
    except (FetchError, SourceFormatError) as exc:
        message = exc.message if isinstance(exc, FetchError) else str(exc)
        async with ctx.session_factory() as session, session.begin():
            await record_poll_failure(
                session,
                adapter.platform_id,
                started_at=started_at,
                finished_at=utcnow(),
                error=message,
                http_status=exc.status_code if isinstance(exc, FetchError) else None,
                attempts=exc.attempts if isinstance(exc, FetchError) else 1,
                duration_ms=exc.duration_ms if isinstance(exc, FetchError) else 0.0,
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


def build_jobs(ctx: WorkerContext) -> list[JobSpec]:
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
    return jobs
