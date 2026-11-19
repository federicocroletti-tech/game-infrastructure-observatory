"""Persist official snapshots: platform status, components, incidents and poll history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from observatory.adapters.base import OfficialIncident, OfficialSnapshot
from observatory.db.models import (
    Component,
    ComponentStatusEvent,
    Incident,
    IncidentUpdate,
    Platform,
    SourcePoll,
)
from observatory.domain.enums import ComponentSource, IncidentSource
from observatory.domain.i18n import untranslated
from observatory.domain.incidents import NO_LONGER_LISTED


@dataclass(frozen=True, slots=True)
class IngestStats:
    components: int
    status_changes: int
    incidents: int
    incidents_closed: int
    updates_added: int


async def _get_platform(session: AsyncSession, platform_id: str) -> Platform:
    platform = await session.get(Platform, platform_id)
    if platform is None:
        raise LookupError(f"platform {platform_id!r} is not registered")
    return platform


async def _ingest_components(
    session: AsyncSession, platform_id: str, snapshot: OfficialSnapshot
) -> tuple[dict[str, Component], int]:
    rows = await session.scalars(
        select(Component).where(
            Component.platform_id == platform_id, Component.source == ComponentSource.OFFICIAL
        )
    )
    by_external_id = {row.external_id: row for row in rows if row.external_id}
    changed: list[tuple[Component, datetime | None]] = []
    seen: set[str] = set()

    for item in snapshot.components:
        seen.add(item.external_id)
        component = by_external_id.get(item.external_id)
        if component is None:
            component = Component(
                platform_id=platform_id,
                key=f"official:{item.external_id}",
                source=ComponentSource.OFFICIAL,
                external_id=item.external_id,
            )
            session.add(component)
            by_external_id[item.external_id] = component
        component.name = item.name
        component.group_name = item.group_name
        component.category = item.category
        component.description = item.description
        component.position = item.position
        component.is_active = True
        if component.official_status != item.status or component.official_status_raw != (
            item.status_raw
        ):
            component.official_status = item.status
            component.official_status_raw = item.status_raw
            component.official_status_changed_at = snapshot.fetched_at
            changed.append((component, item.updated_at))

    await session.flush()
    for component, source_updated_at in changed:
        session.add(
            ComponentStatusEvent(
                component_id=component.id,
                status=component.official_status,
                status_raw=component.official_status_raw,
                observed_at=snapshot.fetched_at,
                source_updated_at=source_updated_at,
            )
        )
    for external_id, component in by_external_id.items():
        if external_id not in seen:
            component.is_active = False  # removed from the official page
    return by_external_id, len(changed)


def _apply_incident(
    incident: Incident,
    item: OfficialIncident,
    components: dict[str, Component],
    fetched_at: datetime,
) -> int:
    incident.kind = item.kind
    incident.title = item.title
    incident.title_i18n = untranslated(item.title)
    incident.status = item.status
    incident.impact = item.impact
    incident.is_active = item.is_active
    incident.started_at = item.started_at
    incident.resolved_at = item.resolved_at
    incident.scheduled_for = item.scheduled_for
    incident.scheduled_until = item.scheduled_until
    incident.source_updated_at = item.updated_at
    incident.url = item.url
    incident.last_seen_at = fetched_at
    incident.components = [
        components[external_id]
        for external_id in item.component_external_ids
        if external_id in components
    ]
    known_updates = {update.external_id for update in incident.updates}
    added = 0
    for update in item.updates:
        if update.external_id in known_updates:
            continue
        incident.updates.append(
            IncidentUpdate(
                external_id=update.external_id,
                status=update.status,
                body=update.body,
                body_i18n=untranslated(update.body),
                published_at=update.published_at,
            )
        )
        added += 1
    return added


async def _ingest_incidents(
    session: AsyncSession,
    platform_id: str,
    snapshot: OfficialSnapshot,
    components: dict[str, Component],
) -> tuple[int, int, int]:
    listed_ids = [item.external_id for item in snapshot.incidents]
    existing = {
        incident.external_id: incident
        for incident in await session.scalars(
            select(Incident)
            .where(
                Incident.platform_id == platform_id,
                Incident.source == IncidentSource.OFFICIAL,
                Incident.external_id.in_(listed_ids),
            )
            .options(selectinload(Incident.updates), selectinload(Incident.components))
        )
    }
    updates_added = 0
    for item in snapshot.incidents:
        incident = existing.get(item.external_id)
        if incident is None:
            incident = Incident(
                platform_id=platform_id,
                source=IncidentSource.OFFICIAL,
                external_id=item.external_id,
                updates=[],
                components=[],
            )
            session.add(incident)
        updates_added += _apply_incident(incident, item, components, snapshot.fetched_at)

    # summary.json lists every unresolved incident: an active one missing from all lists was
    # withdrawn by the source without a published resolution. Its end time stays unknown.
    stale_query = select(Incident).where(
        Incident.platform_id == platform_id,
        Incident.source == IncidentSource.OFFICIAL,
        Incident.is_active.is_(True),
    )
    if listed_ids:
        stale_query = stale_query.where(Incident.external_id.not_in(listed_ids))
    closed = 0
    for incident in await session.scalars(stale_query):
        incident.is_active = False
        incident.status = NO_LONGER_LISTED
        closed += 1
    return len(snapshot.incidents), closed, updates_added


async def apply_official_snapshot(
    session: AsyncSession, platform_id: str, snapshot: OfficialSnapshot, *, started_at: datetime
) -> IngestStats:
    platform = await _get_platform(session, platform_id)
    platform.official_status = snapshot.status
    platform.official_status_raw = snapshot.status_raw
    platform.official_description = snapshot.description
    platform.official_updated_at = snapshot.source_updated_at
    platform.last_poll_at = snapshot.fetched_at
    platform.last_poll_success_at = snapshot.fetched_at
    platform.last_poll_error = "; ".join(snapshot.partial_errors) or None

    components, status_changes = await _ingest_components(session, platform_id, snapshot)
    incidents, closed, updates_added = await _ingest_incidents(
        session, platform_id, snapshot, components
    )
    session.add(
        SourcePoll(
            platform_id=platform_id,
            started_at=started_at,
            finished_at=snapshot.fetched_at,
            success=True,
            http_status=snapshot.http_status,
            duration_ms=snapshot.duration_ms,
            attempts=snapshot.attempts,
            error_message=platform.last_poll_error,
        )
    )
    await session.flush()
    return IngestStats(
        components=len(snapshot.components),
        status_changes=status_changes,
        incidents=incidents,
        incidents_closed=closed,
        updates_added=updates_added,
    )


async def record_poll_failure(
    session: AsyncSession,
    platform_id: str,
    *,
    started_at: datetime,
    finished_at: datetime,
    error: str,
    http_status: int | None,
    attempts: int,
    duration_ms: float,
) -> None:
    """Keep the last known official state untouched; freshness will expose it as stale."""
    platform = await _get_platform(session, platform_id)
    platform.last_poll_at = finished_at
    platform.last_poll_error = error[:2000]
    session.add(
        SourcePoll(
            platform_id=platform_id,
            started_at=started_at,
            finished_at=finished_at,
            success=False,
            http_status=http_status,
            duration_ms=duration_ms,
            attempts=attempts,
            error_message=error[:2000],
        )
    )
    await session.flush()
