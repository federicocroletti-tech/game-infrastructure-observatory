"""Map read-model objects to response schemas."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime

from observatory.db.models import AnalysisResult, Incident, IncidentUpdate, Platform, Probe
from observatory.domain.enums import Freshness, HealthStatus, IncidentSource
from observatory.schemas.analysis import CauseOut, ConfidenceOut, EvidenceOut, FindingOut
from observatory.schemas.common import StatusReadingOut
from observatory.schemas.incidents import (
    AffectedComponentOut,
    IncidentDetailOut,
    IncidentOut,
    IncidentUpdateOut,
)
from observatory.schemas.operations import ProbeActivity, ProbeOut
from observatory.schemas.status import (
    CategoryOut,
    ComponentOut,
    PlatformDetailOut,
    PlatformOut,
    ProbeObservationOut,
    SourceOut,
    StatusCounts,
)
from observatory.services.status_view import (
    ComponentState,
    PlatformState,
    Reading,
    count_statuses,
)

SYNTHETIC_DETECTION_LABEL = "Game Infrastructure Observatory (synthetic detection)"


def reading_out(reading: Reading | None, now: datetime) -> StatusReadingOut | None:
    if reading is None:
        return None
    checked_at = reading.checked_at
    return StatusReadingOut(
        status=reading.value.status,
        freshness=reading.value.freshness,
        basis=reading.value.basis,
        checked_at=checked_at,
        age_seconds=round((now - checked_at).total_seconds(), 1) if checked_at else None,
    )


def _required(reading: Reading, now: datetime) -> StatusReadingOut:
    out = reading_out(reading, now)
    assert out is not None
    return out


def component_out(state: ComponentState, now: datetime) -> ComponentOut:
    component = state.component
    out = ComponentOut(
        id=component.id,
        key=component.key,
        source=component.source,
        name=component.name,
        name_i18n=component.name_i18n,
        group_name=component.group_name,
        category=component.category,
        description_i18n=component.description_i18n,
        reading=_required(state.reading, now),
        status_raw=component.official_status_raw,
        status_changed_at=component.official_status_changed_at,
    )
    check_state = state.check
    if check_state is not None:
        latest = check_state.latest
        out.check_id = check_state.check.id
        out.target = check_state.check.url
        out.verifies = check_state.check.verifies
        out.limitations = list(check_state.check.limitations)
        out.inconclusive_reason = check_state.inconclusive_reason
        out.observations = [
            ProbeObservationOut(
                probe_id=o.probe_id,
                region_id=o.region_id,
                status=o.status,
                last_measured_at=o.last_measured_at,
                last_outcome=o.last_outcome,
            )
            for o in check_state.observations
        ]
        if latest is not None:
            out.last_outcome = latest.outcome
            out.last_http_status = latest.http_status
            out.last_total_ms = latest.total_ms
            out.last_error = latest.error_message
    return out


def platform_out(state: PlatformState, now: datetime) -> PlatformOut:
    platform = state.platform
    return PlatformOut(
        id=platform.id,
        name=platform.name,
        vendor=platform.vendor,
        homepage_url=platform.homepage_url,
        source=SourceOut(
            kind=platform.source_kind,
            name=platform.source_name,
            url=platform.source_url,
            documentation_url=platform.source_documentation_url,
            official_status_page_url=platform.official_status_page_url,
            limitations=list(platform.limitations),
            last_poll_at=platform.last_poll_at,
            last_poll_success_at=platform.last_poll_success_at,
            last_poll_error=platform.last_poll_error,
        ),
        effective=_required(state.effective, now),
        official=reading_out(state.official, now),
        official_description=platform.official_description,
        observed=reading_out(state.observed, now),
        categories=[
            CategoryOut(
                category=c.category,
                effective=_required(c.effective, now),
                official=reading_out(c.official, now),
                observed=reading_out(c.observed, now),
                divergent=c.divergent,
                official_components=c.official_components,
                synthetic_checks=c.synthetic_checks,
                note=c.note,
            )
            for c in state.categories
        ],
        component_counts=StatusCounts(**count_statuses(state.components)),
        active_incidents=state.active_incidents,
        upcoming_maintenances=state.upcoming_maintenances,
        last_updated_at=state.last_updated_at,
    )


def _attention_rank(state: ComponentState) -> tuple[int, str]:
    reading = state.reading
    freshness_penalty = 0 if reading.freshness is Freshness.LIVE else 1
    return (-reading.status.severity - freshness_penalty, state.component.name)


def platform_detail_out(state: PlatformState, now: datetime) -> PlatformDetailOut:
    attention = sorted(
        (
            c
            for c in state.components
            if c.reading.status is not HealthStatus.OPERATIONAL
            or c.reading.freshness is not Freshness.LIVE
        ),
        key=_attention_rank,
    )[:50]
    return PlatformDetailOut(
        **platform_out(state, now).model_dump(),
        attention_components=[component_out(c, now) for c in attention],
    )


def merge_counts(counts: Iterable[StatusCounts]) -> StatusCounts:
    total = StatusCounts()
    for item in counts:
        for name in StatusCounts.model_fields:
            setattr(total, name, getattr(total, name) + getattr(item, name))
    return total


def incident_out(
    incident: Incident, platforms: Mapping[str, Platform], now: datetime
) -> IncidentOut:
    platform = platforms.get(incident.platform_id)
    consistent = incident.resolved_at is None or incident.resolved_at >= incident.started_at
    end = now if incident.is_active else incident.resolved_at
    duration = None
    if end is not None and end >= incident.started_at and incident.started_at <= now:
        duration = round((end - incident.started_at).total_seconds(), 1)
    source_label = (
        platform.source_name
        if platform and incident.source is IncidentSource.OFFICIAL
        else SYNTHETIC_DETECTION_LABEL
    )
    return IncidentOut(
        id=incident.id,
        platform_id=incident.platform_id,
        platform_name=platform.name if platform else incident.platform_id,
        source=incident.source,
        source_label=source_label,
        kind=incident.kind,
        title=incident.title,
        title_i18n=incident.title_i18n,
        status=incident.status,
        impact=incident.impact,
        is_active=incident.is_active,
        started_at=incident.started_at,
        resolved_at=incident.resolved_at,
        scheduled_for=incident.scheduled_for,
        scheduled_until=incident.scheduled_until,
        duration_seconds=duration,
        timeline_consistent=consistent,
        url=incident.url,
        last_seen_at=incident.last_seen_at,
        components=[
            AffectedComponentOut(id=c.id, name=c.name, group_name=c.group_name, category=c.category)
            for c in incident.components
        ],
        affected_categories=sorted(
            {c.category for c in incident.components}, key=lambda c: c.value
        ),
    )


def incident_detail_out(
    incident: Incident, platforms: Mapping[str, Platform], now: datetime
) -> IncidentDetailOut:
    updates: list[IncidentUpdate] = sorted(
        incident.updates, key=lambda u: u.published_at, reverse=True
    )
    return IncidentDetailOut(
        **incident_out(incident, platforms, now).model_dump(),
        updates=[IncidentUpdateOut.model_validate(update) for update in updates],
    )


def probe_out(probe: Probe, activity: ProbeActivity) -> ProbeOut:
    return ProbeOut(
        id=probe.id,
        name=probe.name,
        kind=probe.kind,
        region_id=probe.region_id,
        enabled=probe.enabled,
        last_seen_at=probe.last_seen_at,
        activity=activity,
    )


def finding_out(result: AnalysisResult) -> FindingOut:
    return FindingOut(
        id=result.id,
        rule=result.rule,
        scope=result.scope,
        platform_id=result.platform_id,
        platforms_involved=list(result.platforms_involved),
        severity=result.severity,
        confidence=ConfidenceOut(level=result.confidence, score=result.confidence_score),
        title=result.title,
        summary=result.summary,
        symptoms=list(result.symptoms),
        evidence=[EvidenceOut.model_validate(item) for item in result.evidence],
        possible_causes=[CauseOut.model_validate(item) for item in result.possible_causes],
        missing_information=list(result.missing_information),
        correlation_note=result.correlation_note,
        affected_categories=list(result.affected_categories),
        affected_checks=list(result.affected_checks),
        regions=list(result.regions),
        probes=list(result.probes),
        related_incident_ids=list(result.related_incident_ids),
        detected_incident_id=result.detected_incident_id,
        window_start=result.window_start,
        window_end=result.window_end,
        first_detected_at=result.first_detected_at,
        last_detected_at=result.last_detected_at,
        resolved_at=result.resolved_at,
        is_active=result.resolved_at is None,
    )
