"""Runs the correlation engine and stores its findings.

An active finding keeps one row, identified by its fingerprint: every run refreshes it, and the
first run in which it no longer appears resolves it. A synthetic finding that stays active long
enough opens a detected incident on its platform, closed as recovered when the finding resolves.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.analysis.context import load_context
from observatory.analysis.rules import CONFIDENCE_SCORE, Finding, Thresholds, evaluate
from observatory.config import Settings
from observatory.db.models import AnalysisResult, Incident
from observatory.domain.enums import IncidentImpact, IncidentKind, IncidentSource, Severity

# Only rules built on synthetic evidence open detected incidents: official incidents already exist.
DETECTED_INCIDENT_RULES = frozenset(
    {"check_unavailable", "error_rate_increase", "latency_regression", "multi_component"}
)
DETECTED_STATUS = "detected"
RECOVERED_STATUS = "recovered"


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    active: int
    opened: int
    resolved: int
    incidents_opened: int
    incidents_closed: int


async def run_analysis(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, *, now: datetime
) -> AnalysisReport:
    thresholds = Thresholds.from_settings(settings)
    async with session_factory() as session, session.begin():
        context = await load_context(session, settings, now=now)
        findings = evaluate(context, thresholds)
        return await persist(
            session,
            findings,
            now=now,
            window_start=context.window_start,
            min_incident_minutes=settings.detected_incident_min_minutes,
        )


async def persist(
    session: AsyncSession,
    findings: Sequence[Finding],
    *,
    now: datetime,
    window_start: datetime,
    min_incident_minutes: int,
) -> AnalysisReport:
    previous = {
        row.fingerprint: row
        for row in await session.scalars(
            select(AnalysisResult).where(AnalysisResult.resolved_at.is_(None))
        )
    }
    current: list[AnalysisResult] = []
    opened = 0
    for finding in findings:
        row = previous.pop(finding.fingerprint, None)
        if row is None:
            row = AnalysisResult(fingerprint=finding.fingerprint, first_detected_at=now)
            session.add(row)
            opened += 1
        _apply(row, finding, now=now, window_start=window_start)
        current.append(row)

    resolved = list(previous.values())
    for row in resolved:
        row.resolved_at = now

    incidents_opened = 0
    for row in current:
        if row.detected_incident_id is None:
            if row.platform_id is not None and _opens_incident(row, now, min_incident_minutes):
                incident = _detected_incident(row, row.platform_id, now)
                session.add(incident)
                await session.flush()
                row.detected_incident_id = incident.id
                incidents_opened += 1
        else:
            open_incident = await session.get(Incident, row.detected_incident_id)
            if open_incident is not None and open_incident.is_active:
                open_incident.last_seen_at = now
                open_incident.impact = _impact(row.severity)

    incidents_closed = 0
    for row in resolved:
        if row.detected_incident_id is None:
            continue
        closed_incident = await session.get(Incident, row.detected_incident_id)
        if closed_incident is not None and closed_incident.is_active:
            closed_incident.status = RECOVERED_STATUS
            closed_incident.is_active = False
            closed_incident.resolved_at = now
            closed_incident.last_seen_at = now
            incidents_closed += 1

    return AnalysisReport(
        active=len(current),
        opened=opened,
        resolved=len(resolved),
        incidents_opened=incidents_opened,
        incidents_closed=incidents_closed,
    )


def _apply(row: AnalysisResult, finding: Finding, *, now: datetime, window_start: datetime) -> None:
    row.rule = finding.rule
    row.scope = finding.scope
    row.platform_id = finding.platform_id
    row.severity = finding.severity
    row.confidence = finding.confidence
    row.confidence_score = CONFIDENCE_SCORE[finding.confidence]
    row.title = finding.title
    row.summary = finding.summary
    row.symptoms = list(finding.symptoms)
    row.evidence = list(finding.evidence)
    row.possible_causes = list(finding.possible_causes)
    row.missing_information = list(finding.missing_information)
    row.correlation_note = finding.correlation_note
    row.affected_categories = list(finding.affected_categories)
    row.affected_checks = list(finding.affected_checks)
    row.platforms_involved = list(finding.platforms_involved)
    row.regions = list(finding.regions)
    row.probes = list(finding.probes)
    row.related_incident_ids = list(finding.related_incident_ids)
    row.window_start = window_start
    row.window_end = now
    row.last_detected_at = now


def _opens_incident(row: AnalysisResult, now: datetime, min_incident_minutes: int) -> bool:
    return (
        row.rule in DETECTED_INCIDENT_RULES
        and row.severity is not Severity.INFO
        and now - row.first_detected_at >= timedelta(minutes=min_incident_minutes)
    )


def _detected_incident(row: AnalysisResult, platform_id: str, now: datetime) -> Incident:
    # One incident per episode: the first detection time keeps the identifier unique over time.
    return Incident(
        platform_id=platform_id,
        source=IncidentSource.SYNTHETIC_DETECTION,
        kind=IncidentKind.INCIDENT,
        external_id=f"{row.fingerprint}@{row.first_detected_at:%Y%m%dT%H%M%S}",
        title=row.title["en"],
        title_i18n=row.title,
        status=DETECTED_STATUS,
        impact=_impact(row.severity),
        is_active=True,
        started_at=row.first_detected_at,
        last_seen_at=now,
    )


def _impact(severity: Severity) -> IncidentImpact:
    if severity is Severity.CRITICAL:
        return IncidentImpact.MAJOR
    if severity is Severity.WARNING:
        return IncidentImpact.MINOR
    return IncidentImpact.NONE
