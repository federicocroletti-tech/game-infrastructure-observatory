"""Platform, component, category and overview schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from observatory.domain.enums import (
    CheckOutcome,
    ComponentCategory,
    ComponentSource,
    HealthStatus,
    SourceKind,
)
from observatory.domain.i18n import LocalizedText
from observatory.schemas.common import ApiModel, StatusReadingOut


class SourceOut(ApiModel):
    kind: SourceKind
    name: str
    url: str | None
    documentation_url: str | None
    official_status_page_url: str | None
    limitations: list[LocalizedText]
    last_poll_at: datetime | None = None
    last_poll_success_at: datetime | None = None
    last_poll_error: str | None = None


class ProbeObservationOut(ApiModel):
    probe_id: str
    region_id: str
    status: HealthStatus
    last_measured_at: datetime | None
    last_outcome: CheckOutcome | None


class ComponentOut(ApiModel):
    id: int
    key: str
    source: ComponentSource
    name: str
    name_i18n: LocalizedText | None
    group_name: str | None
    category: ComponentCategory
    description_i18n: LocalizedText | None
    reading: StatusReadingOut
    status_raw: str | None = None
    status_changed_at: datetime | None = None
    # Synthetic components only.
    check_id: str | None = None
    target: str | None = None
    verifies: LocalizedText | None = None
    limitations: list[LocalizedText] = Field(default_factory=list)
    last_outcome: CheckOutcome | None = None
    last_http_status: int | None = None
    last_total_ms: float | None = None
    last_error: str | None = None
    inconclusive_reason: CheckOutcome | None = None
    observations: list[ProbeObservationOut] = Field(default_factory=list)


class CategoryOut(ApiModel):
    category: ComponentCategory
    effective: StatusReadingOut
    official: StatusReadingOut | None
    observed: StatusReadingOut | None
    divergent: bool
    official_components: int
    synthetic_checks: int
    note: LocalizedText | None = None


class StatusCounts(ApiModel):
    operational: int = 0
    degraded: int = 0
    partial_outage: int = 0
    major_outage: int = 0
    maintenance: int = 0
    unknown: int = 0
    stale: int = 0
    total: int = 0


class PlatformOut(ApiModel):
    id: str
    name: str
    vendor: str
    homepage_url: str
    source: SourceOut
    effective: StatusReadingOut
    official: StatusReadingOut | None
    official_description: str | None
    observed: StatusReadingOut | None
    categories: list[CategoryOut]
    component_counts: StatusCounts
    active_incidents: int
    upcoming_maintenances: int
    last_updated_at: datetime | None


class PlatformDetailOut(PlatformOut):
    attention_components: list[ComponentOut] = Field(
        description="Components that are not operational or not live, most severe first"
    )


class OverviewOut(ApiModel):
    generated_at: datetime
    platforms_monitored: int
    services: StatusCounts
    active_incidents: int
    upcoming_maintenances: int
    active_findings: int
    last_updated_at: datetime | None
    platforms: list[PlatformOut]
