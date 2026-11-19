"""Read model: current status of platforms, categories and components.

Official data and synthetic observation are kept side by side; ``effective`` picks the most
authoritative *fresh* reading and never presents stale data as live.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.config import Settings
from observatory.db.models import (
    Component,
    HealthCheck,
    Incident,
    MetricMeasurement,
    Platform,
    Probe,
)
from observatory.domain.enums import (
    CORE_CATEGORIES,
    CheckOutcome,
    ComponentCategory,
    ComponentSource,
    Freshness,
    HealthStatus,
    SourceKind,
    StatusBasis,
)
from observatory.domain.i18n import LocalizedText, lt
from observatory.domain.incidents import UPCOMING_INCIDENT_STATUSES
from observatory.domain.status import (
    UNKNOWN_READING,
    SampleView,
    StatusReading,
    aggregate_statuses,
    compute_freshness,
    effective_reading,
    synthetic_check_status,
)

SAMPLES_PER_PROBE = 10
UNHEALTHY = frozenset({HealthStatus.PARTIAL_OUTAGE, HealthStatus.MAJOR_OUTAGE})


@dataclass(frozen=True, slots=True)
class Reading:
    """A status reading plus the moment its data was last confirmed."""

    value: StatusReading
    checked_at: datetime | None

    @property
    def status(self) -> HealthStatus:
        return self.value.status

    @property
    def freshness(self) -> Freshness:
        return self.value.freshness


UNKNOWN = Reading(UNKNOWN_READING, None)


@dataclass(frozen=True, slots=True)
class Sample:
    probe_id: str
    region_id: str
    measured_at: datetime
    outcome: CheckOutcome
    total_ms: float | None
    http_status: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True, slots=True)
class ProbeObservation:
    probe_id: str
    region_id: str
    status: HealthStatus
    freshness: Freshness
    last_measured_at: datetime | None
    last_outcome: CheckOutcome | None


@dataclass(slots=True)
class CheckState:
    check: HealthCheck
    reading: Reading
    latest: Sample | None
    observations: list[ProbeObservation]
    inconclusive_reason: CheckOutcome | None


@dataclass(slots=True)
class ComponentState:
    component: Component
    reading: Reading
    check: CheckState | None = None


@dataclass(slots=True)
class CategoryState:
    category: ComponentCategory
    effective: Reading
    official: Reading | None
    observed: Reading | None
    divergent: bool
    official_components: int
    synthetic_checks: int
    note: LocalizedText | None


@dataclass(slots=True)
class PlatformState:
    platform: Platform
    official: Reading | None
    observed: Reading | None
    effective: Reading
    categories: list[CategoryState]
    components: list[ComponentState]
    active_incidents: int = 0
    upcoming_maintenances: int = 0
    last_updated_at: datetime | None = None
    checks: list[CheckState] = field(default_factory=list)


def combine(readings: Iterable[Reading], basis: StatusBasis) -> Reading:
    """Roll up readings: live data first, then stale data flagged as stale."""
    readings = list(readings)
    for wanted in (Freshness.LIVE, Freshness.STALE):
        known = [
            r for r in readings if r.freshness is wanted and r.status is not HealthStatus.UNKNOWN
        ]
        if known:
            return Reading(
                StatusReading(aggregate_statuses([r.status for r in known]), wanted, basis),
                max((r.checked_at for r in known if r.checked_at), default=None),
            )
    for wanted in (Freshness.LIVE, Freshness.STALE):
        present = [r for r in readings if r.freshness is wanted]
        if present:
            # Data exists but is inconclusive (e.g. every probe blocked): a known unknown.
            return Reading(
                StatusReading(HealthStatus.UNKNOWN, wanted, basis),
                max((r.checked_at for r in present if r.checked_at), default=None),
            )
    return UNKNOWN


def is_divergent(official: Reading | None, observed: Reading | None) -> bool:
    if official is None or observed is None:
        return False
    both_live = official.freshness is Freshness.LIVE and observed.freshness is Freshness.LIVE
    known = HealthStatus.UNKNOWN not in (official.status, observed.status)
    return both_live and known and (official.status in UNHEALTHY) != (observed.status in UNHEALTHY)


def pick_effective(official: Reading | None, observed: Reading | None) -> Reading:
    """Most authoritative fresh reading; data that exists but is inconclusive beats "no data"."""
    chosen = effective_reading(
        official.value if official else None, observed.value if observed else None
    )
    candidates = [r for r in (official, observed) if r is not None]
    for reading in candidates:
        if reading.value is chosen:
            return reading
    for wanted in (Freshness.LIVE, Freshness.STALE):
        for reading in candidates:
            if reading.freshness is wanted:
                return reading
    return UNKNOWN


class StatusViewService:
    def __init__(self, session: AsyncSession, settings: Settings, now: datetime) -> None:
        self._session = session
        self._settings = settings
        self._now = now

    async def platform_states(self, platform_id: str | None = None) -> list[PlatformState]:
        platforms_query = select(Platform).order_by(Platform.sort_order)
        components_query = select(Component).where(Component.is_active.is_(True))
        checks_query = select(HealthCheck).where(HealthCheck.enabled.is_(True))
        if platform_id is not None:
            platforms_query = platforms_query.where(Platform.id == platform_id)
            components_query = components_query.where(Component.platform_id == platform_id)
            checks_query = checks_query.where(HealthCheck.platform_id == platform_id)

        platforms = list(await self._session.scalars(platforms_query))
        if not platforms:
            return []
        components = list(
            await self._session.scalars(components_query.order_by(Component.position))
        )
        checks = list(await self._session.scalars(checks_query))
        samples = await self._recent_samples([check.id for check in checks])
        incident_counts = await self._incident_counts([p.id for p in platforms])

        check_states = {check.id: self._check_state(check, samples[check.id]) for check in checks}
        states = []
        for platform in platforms:
            states.append(
                self._platform_state(
                    platform,
                    [c for c in components if c.platform_id == platform.id],
                    [s for s in check_states.values() if s.check.platform_id == platform.id],
                    incident_counts.get(platform.id, (0, 0)),
                )
            )
        return states

    async def _recent_samples(self, check_ids: Sequence[str]) -> dict[str, list[Sample]]:
        result: dict[str, list[Sample]] = defaultdict(list)
        if not check_ids:
            return result
        active_probes = await self._session.scalar(
            select(func.count()).select_from(Probe).where(Probe.enabled.is_(True))
        )
        per_check = SAMPLES_PER_PROBE * max(1, int(active_probes or 0))
        lookback = self._now - timedelta(hours=self._settings.analysis_baseline_hours)
        ranked = (
            select(
                MetricMeasurement.check_id,
                MetricMeasurement.probe_id,
                MetricMeasurement.region_id,
                MetricMeasurement.measured_at,
                MetricMeasurement.outcome,
                MetricMeasurement.total_ms,
                MetricMeasurement.http_status,
                MetricMeasurement.error_type,
                MetricMeasurement.error_message,
                func.row_number()
                .over(
                    partition_by=MetricMeasurement.check_id,
                    order_by=MetricMeasurement.measured_at.desc(),
                )
                .label("rank"),
            )
            .where(
                MetricMeasurement.check_id.in_(check_ids),
                MetricMeasurement.measured_at >= lookback,
            )
            .subquery()
        )
        rows = await self._session.execute(
            select(ranked)
            .where(ranked.c.rank <= per_check)
            .order_by(ranked.c.check_id, ranked.c.measured_at.desc())
        )
        for row in rows:
            result[row.check_id].append(
                Sample(
                    probe_id=row.probe_id,
                    region_id=row.region_id,
                    measured_at=row.measured_at,
                    outcome=row.outcome,
                    total_ms=row.total_ms,
                    http_status=row.http_status,
                    error_type=row.error_type,
                    error_message=row.error_message,
                )
            )
        return result

    async def _incident_counts(self, platform_ids: Sequence[str]) -> dict[str, tuple[int, int]]:
        rows = await self._session.execute(
            select(
                Incident.platform_id,
                func.count().filter(Incident.is_active.is_(True)),
                func.count().filter(
                    Incident.is_active.is_(False),
                    Incident.status.in_(UPCOMING_INCIDENT_STATUSES),
                    Incident.scheduled_for >= self._now,
                ),
            )
            .where(Incident.platform_id.in_(platform_ids))
            .group_by(Incident.platform_id)
        )
        return {row[0]: (int(row[1]), int(row[2])) for row in rows}

    def _check_state(self, check: HealthCheck, samples: list[Sample]) -> CheckState:
        stale_after = self._settings.synthetic_stale_after_seconds
        by_probe: dict[str, list[Sample]] = defaultdict(list)
        for sample in samples:
            by_probe[sample.probe_id].append(sample)

        observations: list[ProbeObservation] = []
        readings: list[Reading] = []
        for probe_id, probe_samples in by_probe.items():
            latest = probe_samples[0]
            status = synthetic_check_status(
                [SampleView(s.outcome, s.total_ms) for s in probe_samples],
                degraded_latency_ms=self._settings.synthetic_degraded_latency_ms,
            )
            freshness = compute_freshness(latest.measured_at, self._now, stale_after)
            observations.append(
                ProbeObservation(
                    probe_id,
                    latest.region_id,
                    status,
                    freshness,
                    latest.measured_at,
                    latest.outcome,
                )
            )
            readings.append(
                Reading(StatusReading(status, freshness, StatusBasis.SYNTHETIC), latest.measured_at)
            )

        reading = combine(readings, StatusBasis.SYNTHETIC)
        latest_sample = samples[0] if samples else None
        inconclusive = (
            latest_sample.outcome
            if latest_sample
            and reading.status is HealthStatus.UNKNOWN
            and latest_sample.outcome.is_inconclusive
            else None
        )
        return CheckState(check, reading, latest_sample, observations, inconclusive)

    def _official_reading(self, platform: Platform, status: HealthStatus | None) -> Reading:
        freshness = compute_freshness(
            platform.last_poll_success_at, self._now, self._settings.official_stale_after_seconds
        )
        return Reading(
            StatusReading(status or HealthStatus.UNKNOWN, freshness, StatusBasis.OFFICIAL),
            platform.last_poll_success_at,
        )

    def _platform_state(
        self,
        platform: Platform,
        components: list[Component],
        checks: list[CheckState],
        incident_counts: tuple[int, int],
    ) -> PlatformState:
        has_official = platform.source_kind is SourceKind.STATUSPAGE_API
        official = (
            self._official_reading(platform, platform.official_status) if has_official else None
        )
        observed = combine((c.reading for c in checks), StatusBasis.SYNTHETIC) if checks else None
        checks_by_component = {c.check.component_id: c for c in checks}

        component_states: list[ComponentState] = []
        for component in components:
            if component.source is ComponentSource.OFFICIAL:
                component_states.append(
                    ComponentState(
                        component, self._official_reading(platform, component.official_status)
                    )
                )
            else:
                check_state = checks_by_component.get(component.id)
                reading = check_state.reading if check_state else UNKNOWN
                component_states.append(ComponentState(component, reading, check_state))

        categories = self._categories(platform, component_states, checks)
        effective = pick_effective(official, observed)
        last_updates = [r.checked_at for r in (official, observed) if r and r.checked_at]
        return PlatformState(
            platform=platform,
            official=official,
            observed=observed,
            effective=effective,
            categories=categories,
            components=component_states,
            active_incidents=incident_counts[0],
            upcoming_maintenances=incident_counts[1],
            last_updated_at=max(last_updates, default=None),
            checks=checks,
        )

    def _categories(
        self, platform: Platform, components: list[ComponentState], checks: list[CheckState]
    ) -> list[CategoryState]:
        present = {c.component.category for c in components} | {c.check.category for c in checks}
        ordered = list(CORE_CATEGORIES) + sorted(
            (c for c in present if c not in CORE_CATEGORIES), key=lambda c: c.value
        )
        states = []
        for category in ordered:
            official_items = [
                c.reading
                for c in components
                if c.component.category is category
                and c.component.source is ComponentSource.OFFICIAL
            ]
            synthetic_items = [c.reading for c in checks if c.check.category is category]
            official = combine(official_items, StatusBasis.OFFICIAL) if official_items else None
            observed = combine(synthetic_items, StatusBasis.SYNTHETIC) if synthetic_items else None
            states.append(
                CategoryState(
                    category=category,
                    effective=pick_effective(official, observed),
                    official=official,
                    observed=observed,
                    divergent=is_divergent(official, observed),
                    official_components=len(official_items),
                    synthetic_checks=len(synthetic_items),
                    note=self._category_note(platform, category, official, observed),
                )
            )
        return states

    @staticmethod
    def _category_note(
        platform: Platform,
        category: ComponentCategory,
        official: Reading | None,
        observed: Reading | None,
    ) -> LocalizedText | None:
        if official is not None or observed is not None:
            return None
        declared = platform.uncovered_categories.get(category.value)
        if declared:
            return declared
        return lt(
            "No public source covers this category: status unknown.",
            "Nessuna fonte pubblica copre questa categoria: stato sconosciuto.",
        )


def count_statuses(components: Iterable[ComponentState]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for state in components:
        counts["total"] += 1
        if state.reading.freshness is Freshness.STALE:
            counts["stale"] += 1
        elif state.reading.freshness is Freshness.UNAVAILABLE:
            counts["unknown"] += 1
        else:
            counts[state.reading.status.value] += 1
    return dict(counts)
