"""Facts the correlation rules reason about, read with a few aggregate queries.

Rules never query the database: they receive an ``AnalysisContext`` and return findings. This keeps
them deterministic and lets the tests describe a situation with plain objects.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.config import Settings
from observatory.db.models import (
    Component,
    HealthCheck,
    Incident,
    MetricMeasurement,
    MonitoringRegion,
    Platform,
    Probe,
)
from observatory.domain.enums import (
    CheckOutcome,
    ComponentCategory,
    ComponentSource,
    HealthStatus,
    IncidentImpact,
    IncidentKind,
    IncidentSource,
    SourceKind,
)
from observatory.domain.i18n import LocalizedText, untranslated
from observatory.domain.status import SampleView

# Same horizon the status read model uses: a check is "down" after three failures in a row.
RECENT_SAMPLES = 5
OFFICIAL_DOWN_STATUSES = (
    HealthStatus.DEGRADED,
    HealthStatus.PARTIAL_OUTAGE,
    HealthStatus.MAJOR_OUTAGE,
)

_Key = tuple[str, str]


@dataclass(frozen=True, slots=True)
class Tally:
    """Outcome counts of one check measured by one probe over one period."""

    counts: Mapping[CheckOutcome, int]

    def count(self, *outcomes: CheckOutcome) -> int:
        return sum(self.counts.get(outcome, 0) for outcome in outcomes)

    @property
    def successes(self) -> int:
        return self.count(CheckOutcome.SUCCESS)

    @property
    def failures(self) -> int:
        return sum(n for outcome, n in self.counts.items() if outcome.is_failure)

    @property
    def conclusive(self) -> int:
        return self.successes + self.failures

    def failure_rate(self, min_samples: int) -> float | None:
        """Share of failures among conclusive samples; ``None`` when there are too few to judge."""
        if self.conclusive < min_samples:
            return None
        return self.failures / self.conclusive


@dataclass(frozen=True, slots=True)
class SeriesStats:
    """One synthetic check as measured by one probe: the analysis window against its baseline."""

    check_id: str
    probe_id: str
    window: Tally
    baseline: Tally
    window_median_ms: float | None
    baseline_median_ms: float | None
    recent: tuple[SampleView, ...]  # newest first, including inconclusive samples


@dataclass(frozen=True, slots=True)
class CheckRef:
    id: str
    platform_id: str
    category: ComponentCategory
    name: LocalizedText


@dataclass(frozen=True, slots=True)
class ProbeRef:
    id: str
    name: str
    region_id: str


@dataclass(frozen=True, slots=True)
class PlatformRef:
    id: str
    name: str
    has_official_source: bool
    official_status: HealthStatus | None
    last_poll_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None


@dataclass(frozen=True, slots=True)
class OfficialIncidentRef:
    id: int
    platform_id: str
    title: LocalizedText
    impact: IncidentImpact


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    now: datetime
    window_start: datetime
    checks: Mapping[str, CheckRef]
    probes: Mapping[str, ProbeRef]
    regions: Mapping[str, LocalizedText]
    platforms: Mapping[str, PlatformRef]
    series: tuple[SeriesStats, ...]
    official_components_down: Mapping[str, frozenset[ComponentCategory]]
    official_incidents: Mapping[str, tuple[OfficialIncidentRef, ...]]


async def load_context(
    session: AsyncSession, settings: Settings, *, now: datetime
) -> AnalysisContext:
    window_start = now - timedelta(minutes=settings.analysis_window_minutes)
    baseline_start = window_start - timedelta(hours=settings.analysis_baseline_hours)
    checks = await _checks(session)
    probes = await _probes(session)
    window_counts, window_medians = await _aggregate(session, window_start, now)
    baseline_counts, baseline_medians = await _aggregate(session, baseline_start, window_start)
    recent = await _recent(session, window_start, now)
    series = tuple(
        SeriesStats(
            check_id=check_id,
            probe_id=probe_id,
            window=Tally(window_counts[(check_id, probe_id)]),
            baseline=Tally(baseline_counts.get((check_id, probe_id), Counter())),
            window_median_ms=window_medians.get((check_id, probe_id)),
            baseline_median_ms=baseline_medians.get((check_id, probe_id)),
            recent=tuple(recent.get((check_id, probe_id), ())),
        )
        for check_id, probe_id in sorted(window_counts)
        if check_id in checks and probe_id in probes
    )
    return AnalysisContext(
        now=now,
        window_start=window_start,
        checks=checks,
        probes=probes,
        regions=await _regions(session),
        platforms=await _platforms(session),
        series=series,
        official_components_down=await _official_components_down(session),
        official_incidents=await _official_incidents(session),
    )


async def _regions(session: AsyncSession) -> dict[str, LocalizedText]:
    rows = await session.scalars(select(MonitoringRegion))
    return {region.id: region.name for region in rows}


async def _checks(session: AsyncSession) -> dict[str, CheckRef]:
    rows = await session.scalars(select(HealthCheck).where(HealthCheck.enabled.is_(True)))
    return {
        check.id: CheckRef(
            id=check.id,
            platform_id=check.platform_id,
            category=check.category,
            name=check.name_i18n,
        )
        for check in rows
    }


async def _probes(session: AsyncSession) -> dict[str, ProbeRef]:
    rows = await session.scalars(select(Probe).where(Probe.enabled.is_(True)))
    return {probe.id: ProbeRef(probe.id, probe.name, probe.region_id) for probe in rows}


async def _platforms(session: AsyncSession) -> dict[str, PlatformRef]:
    rows = await session.scalars(select(Platform))
    return {
        platform.id: PlatformRef(
            id=platform.id,
            name=platform.name,
            has_official_source=platform.source_kind is SourceKind.STATUSPAGE_API,
            official_status=platform.official_status,
            last_poll_at=platform.last_poll_at,
            last_success_at=platform.last_poll_success_at,
            last_error=platform.last_poll_error,
        )
        for platform in rows
    }


async def _aggregate(
    session: AsyncSession, start: datetime, end: datetime
) -> tuple[dict[_Key, Counter[CheckOutcome]], dict[_Key, float]]:
    m = MetricMeasurement
    in_period = (m.measured_at >= start, m.measured_at < end)
    count_rows = await session.execute(
        select(m.check_id, m.probe_id, m.outcome, func.count())
        .where(*in_period)
        .group_by(m.check_id, m.probe_id, m.outcome)
    )
    counts: dict[_Key, Counter[CheckOutcome]] = defaultdict(Counter)
    for check_id, probe_id, outcome, n in count_rows:
        counts[(check_id, probe_id)][outcome] += int(n)
    median_rows = await session.execute(
        select(m.check_id, m.probe_id, func.percentile_cont(0.5).within_group(m.total_ms))
        .where(*in_period, m.success.is_(True))
        .group_by(m.check_id, m.probe_id)
    )
    medians = {
        (check_id, probe_id): float(value)
        for check_id, probe_id, value in median_rows
        if value is not None
    }
    return counts, medians


async def _recent(
    session: AsyncSession, start: datetime, end: datetime
) -> dict[_Key, list[SampleView]]:
    m = MetricMeasurement
    ranked = (
        select(
            m.check_id,
            m.probe_id,
            m.outcome,
            m.total_ms,
            func.row_number()
            .over(partition_by=(m.check_id, m.probe_id), order_by=m.measured_at.desc())
            .label("seq"),
        )
        .where(m.measured_at >= start, m.measured_at < end)
        .subquery()
    )
    rows = await session.execute(
        select(ranked.c.check_id, ranked.c.probe_id, ranked.c.outcome, ranked.c.total_ms)
        .where(ranked.c.seq <= RECENT_SAMPLES)
        .order_by(ranked.c.check_id, ranked.c.probe_id, ranked.c.seq)
    )
    recent: dict[_Key, list[SampleView]] = defaultdict(list)
    for check_id, probe_id, outcome, total_ms in rows:
        recent[(check_id, probe_id)].append(SampleView(outcome=outcome, total_ms=total_ms))
    return recent


async def _official_components_down(
    session: AsyncSession,
) -> dict[str, frozenset[ComponentCategory]]:
    rows = await session.execute(
        select(Component.platform_id, Component.category)
        .where(
            Component.source == ComponentSource.OFFICIAL,
            Component.is_active.is_(True),
            Component.official_status.in_(OFFICIAL_DOWN_STATUSES),
        )
        .distinct()
    )
    down: dict[str, set[ComponentCategory]] = defaultdict(set)
    for platform_id, category in rows:
        down[platform_id].add(category)
    return {platform_id: frozenset(categories) for platform_id, categories in down.items()}


async def _official_incidents(
    session: AsyncSession,
) -> dict[str, tuple[OfficialIncidentRef, ...]]:
    rows = await session.scalars(
        select(Incident).where(
            Incident.source == IncidentSource.OFFICIAL,
            Incident.kind == IncidentKind.INCIDENT,
            Incident.is_active.is_(True),
        )
    )
    grouped: dict[str, list[OfficialIncidentRef]] = defaultdict(list)
    for incident in rows:
        title = incident.title_i18n or untranslated(incident.title)
        grouped[incident.platform_id].append(
            OfficialIncidentRef(
                id=incident.id,
                platform_id=incident.platform_id,
                title=title,
                impact=incident.impact,
            )
        )
    return {platform_id: tuple(items) for platform_id, items in grouped.items()}
