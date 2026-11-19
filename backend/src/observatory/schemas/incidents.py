from __future__ import annotations

from datetime import datetime

from observatory.domain.enums import ComponentCategory, IncidentImpact, IncidentKind, IncidentSource
from observatory.domain.i18n import LocalizedText
from observatory.schemas.common import ApiModel


class AffectedComponentOut(ApiModel):
    id: int
    name: str
    group_name: str | None
    category: ComponentCategory


class IncidentOut(ApiModel):
    id: int
    platform_id: str
    platform_name: str
    source: IncidentSource
    source_label: str
    kind: IncidentKind
    title: str
    title_i18n: LocalizedText | None
    status: str
    impact: IncidentImpact
    is_active: bool
    started_at: datetime
    resolved_at: datetime | None
    scheduled_for: datetime | None
    scheduled_until: datetime | None
    duration_seconds: float | None
    timeline_consistent: bool
    url: str | None
    last_seen_at: datetime
    components: list[AffectedComponentOut]
    affected_categories: list[ComponentCategory]


class IncidentUpdateOut(ApiModel):
    id: int
    status: str
    body: str
    body_i18n: LocalizedText | None
    published_at: datetime


class IncidentDetailOut(IncidentOut):
    updates: list[IncidentUpdateOut]
