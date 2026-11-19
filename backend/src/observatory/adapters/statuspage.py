"""Generic adapter for public Atlassian Statuspage v2 APIs (documented at <page>/api)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, ClassVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from observatory.adapters.base import (
    CategoryRule,
    OfficialComponent,
    OfficialIncident,
    OfficialIncidentUpdate,
    OfficialSnapshot,
    PlatformAdapter,
    SourceFormatError,
    classify_component,
)
from observatory.domain.enums import IncidentKind
from observatory.domain.status import (
    map_statuspage_component_status,
    map_statuspage_impact,
    map_statuspage_indicator,
)
from observatory.http.client import FetchError, ResilientHttpClient

logger = logging.getLogger(__name__)


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class SpPage(_Model):
    id: str
    name: str
    url: str | None = None
    updated_at: AwareDatetime | None = None


class SpStatus(_Model):
    indicator: str
    description: str | None = None


class SpComponent(_Model):
    id: str
    name: str
    status: str
    position: int = 0
    description: str | None = None
    group: bool = False
    group_id: str | None = None
    updated_at: AwareDatetime | None = None


class SpComponentRef(_Model):
    id: str


class SpIncidentUpdate(_Model):
    id: str
    status: str
    body: str = ""
    created_at: AwareDatetime
    display_at: AwareDatetime | None = None


class SpIncident(_Model):
    id: str
    name: str
    status: str
    impact: str | None = None
    created_at: AwareDatetime
    started_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    resolved_at: AwareDatetime | None = None
    scheduled_for: AwareDatetime | None = None
    scheduled_until: AwareDatetime | None = None
    shortlink: str | None = None
    components: list[SpComponentRef] = Field(default_factory=list)
    incident_updates: list[SpIncidentUpdate] = Field(default_factory=list)


class SpSummary(_Model):
    page: SpPage
    status: SpStatus
    components: list[SpComponent] = Field(default_factory=list)
    incidents: list[SpIncident] = Field(default_factory=list)
    scheduled_maintenances: list[SpIncident] = Field(default_factory=list)


class SpIncidentList(_Model):
    incidents: list[SpIncident] = Field(default_factory=list)


class SpMaintenanceList(_Model):
    scheduled_maintenances: list[SpIncident] = Field(default_factory=list)


def _utc(value: datetime | None) -> datetime | None:
    return value.astimezone(UTC) if value is not None else None


def _validate[M: BaseModel](model: type[M], payload: Any, endpoint: str) -> M:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise SourceFormatError(
            f"{endpoint}: unexpected payload ({exc.error_count()} errors)"
        ) from exc


def _convert_incident(raw: SpIncident, kind: IncidentKind, base_url: str) -> OfficialIncident:
    updates = tuple(
        OfficialIncidentUpdate(
            external_id=update.id,
            status=update.status,
            body=update.body,
            published_at=(update.display_at or update.created_at).astimezone(UTC),
        )
        for update in raw.incident_updates
    )
    return OfficialIncident(
        external_id=raw.id,
        kind=kind,
        title=raw.name,
        status=raw.status,
        impact=map_statuspage_impact(raw.impact),
        started_at=(raw.started_at or raw.scheduled_for or raw.created_at).astimezone(UTC),
        resolved_at=_utc(raw.resolved_at),
        scheduled_for=_utc(raw.scheduled_for),
        scheduled_until=_utc(raw.scheduled_until),
        updated_at=_utc(raw.updated_at),
        url=raw.shortlink or f"{base_url}/incidents/{raw.id}",
        component_external_ids=tuple(ref.id for ref in raw.components),
        updates=updates,
    )


def parse_statuspage(
    *,
    base_url: str,
    summary: Any,
    incidents: Any | None,
    maintenances: Any | None,
    rules: Sequence[CategoryRule],
    fetched_at: datetime,
    http_status: int,
    attempts: int,
    duration_ms: float,
    partial_errors: Sequence[str] = (),
) -> OfficialSnapshot:
    """Pure conversion of Statuspage v2 payloads into an :class:`OfficialSnapshot`."""
    parsed = _validate(SpSummary, summary, "summary.json")

    groups = {item.id: item for item in parsed.components if item.group}
    components: list[OfficialComponent] = []
    for item in parsed.components:
        if item.group:
            continue  # group rows are roll-ups of their children
        group = groups.get(item.group_id) if item.group_id else None
        group_position = group.position if group else item.position
        components.append(
            OfficialComponent(
                external_id=item.id,
                name=item.name,
                group_name=group.name if group else None,
                category=classify_component(rules, item.name, group.name if group else None),
                status=map_statuspage_component_status(item.status),
                status_raw=item.status,
                position=group_position * 1000 + item.position,
                description=item.description,
                updated_at=_utc(item.updated_at),
            )
        )
    components.sort(key=lambda component: (component.position, component.name))

    merged: dict[str, OfficialIncident] = {}

    def add(raw_items: Sequence[SpIncident], kind: IncidentKind) -> None:
        for raw in raw_items:
            incident = _convert_incident(raw, kind, base_url)
            current = merged.get(incident.external_id)
            newest = incident.updated_at or incident.started_at
            if current is None or newest >= (current.updated_at or current.started_at):
                merged[incident.external_id] = incident

    if incidents is not None:
        add(_validate(SpIncidentList, incidents, "incidents.json").incidents, IncidentKind.INCIDENT)
    if maintenances is not None:
        add(
            _validate(
                SpMaintenanceList, maintenances, "scheduled-maintenances.json"
            ).scheduled_maintenances,
            IncidentKind.MAINTENANCE,
        )
    add(parsed.incidents, IncidentKind.INCIDENT)
    add(parsed.scheduled_maintenances, IncidentKind.MAINTENANCE)

    return OfficialSnapshot(
        fetched_at=fetched_at,
        status=map_statuspage_indicator(parsed.status.indicator),
        status_raw=parsed.status.indicator,
        description=parsed.status.description,
        source_updated_at=_utc(parsed.page.updated_at),
        components=tuple(components),
        incidents=tuple(merged.values()),
        history_complete=incidents is not None and maintenances is not None,
        http_status=http_status,
        attempts=attempts,
        duration_ms=duration_ms,
        partial_errors=tuple(partial_errors),
    )


class StatuspageAdapter(PlatformAdapter):
    base_url: ClassVar[str]
    category_rules: ClassVar[tuple[CategoryRule, ...]] = ()

    @property
    def has_official_source(self) -> bool:
        return True

    async def fetch_official(
        self, http: ResilientHttpClient, *, now: datetime, request_timeout: float
    ) -> OfficialSnapshot:
        api = f"{self.base_url}/api/v2"
        # summary.json is mandatory: status, components and unresolved incidents.
        summary = await http.get_json(f"{api}/summary.json", request_timeout=request_timeout)
        # History endpoints are best effort: without them resolved incidents are not updated.
        partial_errors: list[str] = []
        optional: dict[str, Any | None] = {}
        attempts, duration = summary.attempts, summary.duration_ms
        for name in ("incidents.json", "scheduled-maintenances.json"):
            try:
                result = await http.get_json(f"{api}/{name}", request_timeout=request_timeout)
            except FetchError as exc:
                partial_errors.append(f"{name}: {exc.message}")
                optional[name] = None
                attempts += exc.attempts
                duration += exc.duration_ms
                logger.warning(
                    "official_history_unavailable",
                    extra={"platform": self.platform_id, "endpoint": name, "error": exc.message},
                )
            else:
                optional[name] = result.data
                attempts += result.attempts
                duration += result.duration_ms
        return parse_statuspage(
            base_url=self.base_url,
            summary=summary.data,
            incidents=optional["incidents.json"],
            maintenances=optional["scheduled-maintenances.json"],
            rules=self.category_rules,
            fetched_at=now,
            http_status=summary.status_code,
            attempts=attempts,
            duration_ms=duration,
            partial_errors=partial_errors,
        )
