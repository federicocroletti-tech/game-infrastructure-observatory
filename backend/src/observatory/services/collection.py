"""One synthetic collection cycle, for hosts without a long-running worker (e.g. Vercel).

Safeguards:
- the probe region is verified against the hosting platform's runtime region when available,
  so measurements are never attributed to a region they were not collected from;
- cycles are serialised with a transaction-level PostgreSQL advisory lock and refused when
  started less than ``collect_min_interval_seconds`` after the previous one, so overlapping
  triggers (or a leaked token) cannot multiply the requests sent to the monitored platforms.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.base import PlatformAdapter
from observatory.catalog.schema import Catalog, CheckSpec
from observatory.config import Settings
from observatory.db.models import JobHeartbeat
from observatory.http.client import HostRateLimiter
from observatory.http.errors import describe
from observatory.monitoring.models import CheckResult
from observatory.monitoring.runner import Resolver, SyntheticRunner, system_resolver
from observatory.services.catalog_sync import sync_catalog
from observatory.services.heartbeats import record_job_run
from observatory.services.measurements import store_results
from observatory.services.probes import ensure_embedded_probe
from observatory.timeutils import utcnow

logger = logging.getLogger(__name__)

COLLECT_JOB = "synthetic:collect"
COLLECT_LOCK_KEY = 7_311_853_002
# Refusals that happen before any check runs: the heartbeat of the other cycle is kept.
_NOT_STARTED = frozenset({"collection_in_progress", "collection_too_soon"})

# Vercel compute regions (https://vercel.com/docs/regions) -> monitoring regions.
# cpt1 (Cape Town) and syd1 (Sydney) have no matching monitoring region and are refused.
VERCEL_REGIONS: dict[str, str] = {
    **dict.fromkeys(("arn1", "cdg1", "dub1", "fra1", "lhr1"), "europe"),
    **dict.fromkeys(("cle1", "iad1", "pdx1", "sfo1", "yul1"), "north-america"),
    "gru1": "south-america",
    **dict.fromkeys(("bom1", "hkg1", "hnd1", "icn1", "kix1", "sin1"), "asia"),
}


class CollectionError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class CollectionReport:
    probe_id: str
    region_id: str
    runtime_region: str | None
    checks: int
    accepted: int
    rejected: int
    outcomes: dict[str, int]
    duration_ms: float = 0.0


def verify_runtime_region(settings: Settings, environ: Mapping[str, str]) -> str | None:
    """Return the platform region ID when running on Vercel, after checking it matches.

    Outside Vercel the configured ``PROBE_REGION`` applies (validated at probe registration).
    """
    if environ.get("VERCEL") != "1":
        return None
    runtime = environ.get("VERCEL_REGION")
    if not runtime:
        raise CollectionError(
            409, "region_unverifiable", "VERCEL_REGION is not set: the probe region is unverified"
        )
    mapped = VERCEL_REGIONS.get(runtime)
    if mapped is None:
        raise CollectionError(
            409, "region_unmapped", f"Vercel region {runtime!r} has no monitoring region"
        )
    if mapped != settings.probe_region:
        raise CollectionError(
            409,
            "region_mismatch",
            f"the function runs in {runtime!r} ({mapped}) but PROBE_REGION is "
            f"{settings.probe_region!r}: measurements would be misattributed",
        )
    return runtime


async def _run_checks(
    runner: SyntheticRunner, specs: Sequence[CheckSpec], concurrency: int
) -> list[CheckResult]:
    semaphore = asyncio.Semaphore(concurrency)

    async def one(spec: CheckSpec) -> CheckResult:
        async with semaphore:
            return await runner.run(spec)

    return list(await asyncio.gather(*(one(spec) for spec in specs)))


async def _locked_cycle(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    adapters: Mapping[str, PlatformAdapter],
    catalog: Catalog,
    *,
    client: httpx.AsyncClient,
    resolver: Resolver,
    clock: Callable[[], datetime],
    started_at: datetime,
    runtime_region: str | None,
) -> CollectionReport:
    async with session_factory() as session, session.begin():
        acquired = await session.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": COLLECT_LOCK_KEY}
        )
        if not acquired:
            raise CollectionError(409, "collection_in_progress", "a collection cycle is running")
        previous = await session.scalar(
            select(JobHeartbeat.last_started_at).where(JobHeartbeat.name == COLLECT_JOB)
        )
        min_gap = settings.collect_min_interval_seconds
        if previous is not None and started_at - previous < timedelta(seconds=min_gap):
            raise CollectionError(
                429, "collection_too_soon", f"the previous cycle started less than {min_gap} s ago"
            )
        await sync_catalog(session, adapters, catalog)
        probe = await ensure_embedded_probe(session, settings)
        if probe is None:
            raise CollectionError(409, "probe_disabled", "EMBEDDED_PROBE_ENABLED is false")

        runner = SyntheticRunner(
            client,
            HostRateLimiter(settings.http_per_host_min_interval_seconds),
            max_body_bytes=settings.synthetic_max_body_bytes,
            retries=settings.synthetic_retries,
            clock=clock,
            resolver=resolver,
        )
        results = await _run_checks(runner, catalog.enabled_specs(), settings.synthetic_concurrency)
        now = clock()
        stored = await store_results(
            session,
            probe,
            results,
            oldest_accepted=now - timedelta(days=settings.raw_retention_days),
            now=now,
        )
    outcomes = Counter(result.outcome.value for result in results)
    return CollectionReport(
        probe_id=probe.id,
        region_id=probe.region_id,
        runtime_region=runtime_region,
        checks=len(results),
        accepted=stored.accepted,
        rejected=len(stored.rejected),
        outcomes=dict(sorted(outcomes.items())),
    )


async def run_collection_cycle(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    adapters: Mapping[str, PlatformAdapter],
    catalog: Catalog,
    *,
    client: httpx.AsyncClient,
    environ: Mapping[str, str],
    resolver: Resolver = system_resolver,
    clock: Callable[[], datetime] = utcnow,
) -> CollectionReport:
    runtime_region = verify_runtime_region(settings, environ)
    started_at = clock()
    started = time.perf_counter()

    async def record(error: str | None) -> float:
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        async with session_factory() as session, session.begin():
            await record_job_run(
                session,
                name=COLLECT_JOB,
                expected_interval_seconds=settings.synthetic_interval_seconds,
                started_at=started_at,
                finished_at=clock(),
                duration_ms=duration_ms,
                error=error,
            )
        return duration_ms

    try:
        report = await _locked_cycle(
            session_factory,
            settings,
            adapters,
            catalog,
            client=client,
            resolver=resolver,
            clock=clock,
            started_at=started_at,
            runtime_region=runtime_region,
        )
    except CollectionError as exc:
        if exc.code not in _NOT_STARTED:
            await record(exc.message)
        raise
    except Exception as exc:
        await record(describe(exc, limit=2000))
        raise
    duration_ms = await record(None)
    logger.info(
        "collection_cycle_completed",
        extra={
            "probe": report.probe_id,
            "region": report.region_id,
            "runtime_region": runtime_region,
            "checks": report.checks,
            "outcomes": report.outcomes,
            "duration_ms": duration_ms,
        },
    )
    return replace(report, duration_ms=duration_ms)
