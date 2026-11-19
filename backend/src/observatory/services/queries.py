"""Read queries for incidents, regions/probes, analysis results and service health."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from observatory import __version__
from observatory.db.models import (
    AnalysisResult,
    Incident,
    JobHeartbeat,
    MonitoringRegion,
    Probe,
)
from observatory.domain.enums import IncidentKind, IncidentSource, Severity
from observatory.domain.incidents import UPCOMING_INCIDENT_STATUSES
from observatory.schemas.operations import (
    ComponentHealthOut,
    HealthOut,
    JobHealthOut,
    ProbeActivity,
)

IncidentState = Literal["active", "upcoming", "resolved", "all"]
FindingState = Literal["active", "resolved", "all"]
ANALYSIS_JOB = "analysis"


async def list_incidents(
    session: AsyncSession,
    *,
    state: IncidentState,
    platform_id: str | None,
    source: IncidentSource | None,
    kind: IncidentKind | None,
    start: datetime | None,
    end: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[Incident], int]:
    query = select(Incident)
    if platform_id:
        query = query.where(Incident.platform_id == platform_id)
    if source:
        query = query.where(Incident.source == source)
    if kind:
        query = query.where(Incident.kind == kind)
    if state == "active":
        query = query.where(Incident.is_active.is_(True))
    elif state == "upcoming":
        query = query.where(
            Incident.is_active.is_(False), Incident.status.in_(UPCOMING_INCIDENT_STATUSES)
        )
    elif state == "resolved":
        query = query.where(
            Incident.is_active.is_(False), Incident.status.not_in(UPCOMING_INCIDENT_STATUSES)
        )
    # Interval overlap with [start, end): ongoing incidents overlap any later window.
    if start is not None:
        query = query.where((Incident.resolved_at.is_(None)) | (Incident.resolved_at >= start))
    if end is not None:
        query = query.where(Incident.started_at < end)

    total = int(await session.scalar(select(func.count()).select_from(query.subquery())) or 0)
    if state == "upcoming":
        order = [Incident.scheduled_for.asc().nulls_last(), Incident.id]
    else:
        order = [Incident.is_active.desc(), Incident.started_at.desc(), Incident.id.desc()]
    rows = await session.scalars(
        query.options(selectinload(Incident.components))
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


async def get_incident(session: AsyncSession, incident_id: int) -> Incident | None:
    return await session.scalar(
        select(Incident)
        .where(Incident.id == incident_id)
        .options(selectinload(Incident.components), selectinload(Incident.updates))
    )


def probe_activity(probe: Probe, now: datetime, stale_after_seconds: int) -> ProbeActivity:
    if not probe.enabled:
        return "disabled"
    if probe.last_seen_at is None:
        return "never_seen"
    age = (now - probe.last_seen_at).total_seconds()
    return "active" if age <= stale_after_seconds else "stale"


async def list_regions_with_probes(
    session: AsyncSession,
) -> list[tuple[MonitoringRegion, list[Probe]]]:
    regions = list(
        await session.scalars(select(MonitoringRegion).order_by(MonitoringRegion.sort_order))
    )
    probes = list(await session.scalars(select(Probe).order_by(Probe.id)))
    return [(region, [p for p in probes if p.region_id == region.id]) for region in regions]


_SEVERITY_ORDER = case(
    (AnalysisResult.severity == Severity.CRITICAL, 2),
    (AnalysisResult.severity == Severity.WARNING, 1),
    else_=0,
)


async def list_findings(
    session: AsyncSession,
    *,
    state: FindingState,
    platform_id: str | None,
    severity: Severity | None,
    limit: int,
    offset: int,
) -> tuple[list[AnalysisResult], int]:
    query = select(AnalysisResult)
    if state == "active":
        query = query.where(AnalysisResult.resolved_at.is_(None))
    elif state == "resolved":
        query = query.where(AnalysisResult.resolved_at.is_not(None))
    if platform_id:
        query = query.where(
            (AnalysisResult.platform_id == platform_id)
            | AnalysisResult.platforms_involved.contains([platform_id])
        )
    if severity:
        query = query.where(AnalysisResult.severity == severity)
    total = int(await session.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = await session.scalars(
        query.order_by(
            AnalysisResult.resolved_at.is_not(None),
            _SEVERITY_ORDER.desc(),
            AnalysisResult.last_detected_at.desc(),
            AnalysisResult.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


async def count_active_findings(session: AsyncSession) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(AnalysisResult)
            .where(AnalysisResult.resolved_at.is_(None))
        )
        or 0
    )


async def last_analysis_run(session: AsyncSession) -> datetime | None:
    return await session.scalar(
        select(JobHeartbeat.last_success_at).where(JobHeartbeat.name == ANALYSIS_JOB)
    )


def _job_overdue(job: JobHeartbeat, now: datetime) -> bool:
    reference = job.last_success_at or job.last_started_at
    if reference is None:
        return True
    return now - reference > timedelta(seconds=max(job.expected_interval_seconds * 3, 180))


async def health_report(session: AsyncSession, now: datetime) -> HealthOut:
    started = time.perf_counter()
    await session.execute(text("SELECT 1"))
    database = ComponentHealthOut(
        status="ok", detail=f"{(time.perf_counter() - started) * 1000:.1f} ms"
    )

    heartbeats = list(await session.scalars(select(JobHeartbeat).order_by(JobHeartbeat.name)))
    jobs = [
        JobHealthOut(
            name=job.name,
            expected_interval_seconds=job.expected_interval_seconds,
            last_success_at=job.last_success_at,
            last_finished_at=job.last_finished_at,
            last_error=job.last_error,
            run_count=job.run_count,
            failure_count=job.failure_count,
            overdue=_job_overdue(job, now),
        )
        for job in heartbeats
    ]
    if not jobs:
        worker = ComponentHealthOut(status="not_started", detail="no job has run yet")
    else:
        overdue = [job.name for job in jobs if job.overdue]
        if len(overdue) == len(jobs):
            worker = ComponentHealthOut(status="down", detail="every job is overdue")
        elif overdue:
            worker = ComponentHealthOut(status="degraded", detail=f"overdue: {', '.join(overdue)}")
        else:
            worker = ComponentHealthOut(status="ok")
    return HealthOut(
        status="ok" if worker.status == "ok" else "degraded",
        version=__version__,
        time=now,
        database=database,
        worker=worker,
        jobs=jobs,
    )
