"""Pure status logic: normalisation of source values, freshness and aggregation.

Nothing in this module performs I/O, which keeps the rules easy to test and to explain.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from observatory.domain.enums import (
    CheckOutcome,
    Freshness,
    HealthStatus,
    IncidentImpact,
    StatusBasis,
)

STATUSPAGE_COMPONENT_STATUS: dict[str, HealthStatus] = {
    "operational": HealthStatus.OPERATIONAL,
    "degraded_performance": HealthStatus.DEGRADED,
    "partial_outage": HealthStatus.PARTIAL_OUTAGE,
    "major_outage": HealthStatus.MAJOR_OUTAGE,
    "under_maintenance": HealthStatus.MAINTENANCE,
}

# Statuspage page indicator: "none" = All Systems Operational, "major" = Partial System Outage,
# "critical" = Major System Outage.
STATUSPAGE_INDICATOR_STATUS: dict[str, HealthStatus] = {
    "none": HealthStatus.OPERATIONAL,
    "minor": HealthStatus.DEGRADED,
    "major": HealthStatus.PARTIAL_OUTAGE,
    "critical": HealthStatus.MAJOR_OUTAGE,
    "maintenance": HealthStatus.MAINTENANCE,
}

STATUSPAGE_IMPACT: dict[str, IncidentImpact] = {
    "none": IncidentImpact.NONE,
    "maintenance": IncidentImpact.NONE,
    "minor": IncidentImpact.MINOR,
    "major": IncidentImpact.MAJOR,
    "critical": IncidentImpact.CRITICAL,
}


def map_statuspage_component_status(raw: str | None) -> HealthStatus:
    return STATUSPAGE_COMPONENT_STATUS.get(raw or "", HealthStatus.UNKNOWN)


def map_statuspage_indicator(raw: str | None) -> HealthStatus:
    return STATUSPAGE_INDICATOR_STATUS.get(raw or "", HealthStatus.UNKNOWN)


def map_statuspage_impact(raw: str | None) -> IncidentImpact:
    return STATUSPAGE_IMPACT.get(raw or "", IncidentImpact.UNKNOWN)


def compute_freshness(
    last_success_at: datetime | None, now: datetime, stale_after_seconds: float
) -> Freshness:
    if last_success_at is None:
        return Freshness.UNAVAILABLE
    age = (now - last_success_at).total_seconds()
    return Freshness.LIVE if age <= stale_after_seconds else Freshness.STALE


def worst_status(statuses: Iterable[HealthStatus]) -> HealthStatus:
    """Most severe known status; ``UNKNOWN`` only when nothing is known."""
    known = [status for status in statuses if status is not HealthStatus.UNKNOWN]
    if not known:
        return HealthStatus.UNKNOWN
    return max(known, key=lambda status: status.severity)


def aggregate_statuses(statuses: Sequence[HealthStatus]) -> HealthStatus:
    """Roll component statuses up to a platform or category status.

    A single failing component never makes the whole platform a major outage: that requires
    every known component to be down.
    """
    known = [status for status in statuses if status is not HealthStatus.UNKNOWN]
    if not known:
        return HealthStatus.UNKNOWN
    if all(status is HealthStatus.MAJOR_OUTAGE for status in known):
        return HealthStatus.MAJOR_OUTAGE
    if any(status in (HealthStatus.MAJOR_OUTAGE, HealthStatus.PARTIAL_OUTAGE) for status in known):
        return HealthStatus.PARTIAL_OUTAGE
    if any(status is HealthStatus.DEGRADED for status in known):
        return HealthStatus.DEGRADED
    if any(status is HealthStatus.MAINTENANCE for status in known):
        return HealthStatus.MAINTENANCE
    return HealthStatus.OPERATIONAL


@dataclass(frozen=True, slots=True)
class SampleView:
    outcome: CheckOutcome
    total_ms: float | None


def synthetic_check_status(
    samples_newest_first: Sequence[SampleView],
    *,
    degraded_latency_ms: float,
    window: int = 5,
    consecutive_failures_for_outage: int = 3,
) -> HealthStatus:
    """Status of a single synthetic check from its most recent conclusive samples.

    - the latest ``consecutive_failures_for_outage`` samples all failed -> major outage;
    - the latest sample failed, two failures in the window, or the latest is slow -> degraded;
    - a single isolated failure further back is shown in charts but does not flip the status.

    Inconclusive samples (blocked, rate limited, untrusted certificate, probe-side errors) are
    ignored: they say nothing about the target. Without conclusive samples: ``UNKNOWN``.
    """
    conclusive = [s for s in samples_newest_first if not s.outcome.is_inconclusive][:window]
    if not conclusive:
        return HealthStatus.UNKNOWN

    leading_failures = 0
    for sample in conclusive:
        if not sample.outcome.is_failure:
            break
        leading_failures += 1
    if leading_failures >= consecutive_failures_for_outage:
        return HealthStatus.MAJOR_OUTAGE

    failures = sum(1 for sample in conclusive if sample.outcome.is_failure)
    latest = conclusive[0]
    slow = latest.total_ms is not None and latest.total_ms > degraded_latency_ms
    if leading_failures >= 1 or failures >= 2 or slow:
        return HealthStatus.DEGRADED
    return HealthStatus.OPERATIONAL


@dataclass(frozen=True, slots=True)
class StatusReading:
    status: HealthStatus
    freshness: Freshness
    basis: StatusBasis


UNKNOWN_READING = StatusReading(HealthStatus.UNKNOWN, Freshness.UNAVAILABLE, StatusBasis.NONE)


def effective_reading(
    official: StatusReading | None, observed: StatusReading | None
) -> StatusReading:
    """Official data wins when live; synthetic observation is the fallback.

    When nothing is live the most authoritative stale reading is returned, flagged as stale,
    so clients can show a "last known" value without presenting it as current.
    """
    candidates = [reading for reading in (official, observed) if reading is not None]
    for wanted in (Freshness.LIVE, Freshness.STALE):
        for reading in candidates:
            if reading.freshness is wanted and reading.status is not HealthStatus.UNKNOWN:
                return reading
    return UNKNOWN_READING
