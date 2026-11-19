"""Platform adapter contract.

Each platform has its own adapter that declares *where its data comes from* and *what that
source cannot tell*. Adapters with a documented structured source implement
:meth:`PlatformAdapter.fetch_official`; the others rely on synthetic checks only.
"""

from __future__ import annotations

import re
from abc import ABC
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

from observatory.domain.enums import (
    ComponentCategory,
    HealthStatus,
    IncidentImpact,
    IncidentKind,
    SourceKind,
)
from observatory.domain.i18n import LocalizedText
from observatory.domain.incidents import is_active_status
from observatory.http.client import ResilientHttpClient


@dataclass(frozen=True, slots=True)
class PlatformDescriptor:
    id: str
    name: str
    vendor: str
    homepage_url: str
    official_status_page_url: str | None
    sort_order: int
    source_kind: SourceKind
    source_name: str
    source_url: str | None
    source_documentation_url: str | None
    limitations: tuple[LocalizedText, ...]
    # Categories no public source can cover, with the reason (always reported as unknown).
    uncovered_categories: Mapping[ComponentCategory, LocalizedText] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CategoryRule:
    """Maps an official component to a category from its name or group (first match wins)."""

    category: ComponentCategory
    name: str | None = None
    group: str | None = None

    def matches(self, component_name: str, group_name: str | None) -> bool:
        if self.name and re.search(self.name, component_name, re.IGNORECASE):
            return True
        return bool(self.group and group_name and re.search(self.group, group_name, re.IGNORECASE))


def classify_component(
    rules: Sequence[CategoryRule], component_name: str, group_name: str | None
) -> ComponentCategory:
    for rule in rules:
        if rule.matches(component_name, group_name):
            return rule.category
    return ComponentCategory.OTHER


@dataclass(frozen=True, slots=True)
class OfficialComponent:
    external_id: str
    name: str
    group_name: str | None
    category: ComponentCategory
    status: HealthStatus
    status_raw: str
    position: int
    description: str | None
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class OfficialIncidentUpdate:
    external_id: str
    status: str
    body: str
    published_at: datetime


@dataclass(frozen=True, slots=True)
class OfficialIncident:
    external_id: str
    kind: IncidentKind
    title: str
    status: str
    impact: IncidentImpact
    started_at: datetime
    resolved_at: datetime | None
    scheduled_for: datetime | None
    scheduled_until: datetime | None
    updated_at: datetime | None
    url: str | None
    component_external_ids: tuple[str, ...]
    updates: tuple[OfficialIncidentUpdate, ...]

    @property
    def is_active(self) -> bool:
        return is_active_status(self.status)


@dataclass(frozen=True, slots=True)
class OfficialSnapshot:
    fetched_at: datetime
    status: HealthStatus
    status_raw: str
    description: str | None
    source_updated_at: datetime | None
    components: tuple[OfficialComponent, ...]
    incidents: tuple[OfficialIncident, ...]
    # True when the incident/maintenance history was fetched: only then can the absence of an
    # incident from the lists be interpreted.
    history_complete: bool
    http_status: int
    attempts: int
    duration_ms: float
    partial_errors: tuple[str, ...] = ()


class SourceFormatError(Exception):
    """The source answered, but not with the documented structure."""


class PlatformAdapter(ABC):
    descriptor: ClassVar[PlatformDescriptor]

    @property
    def platform_id(self) -> str:
        return self.descriptor.id

    @property
    def has_official_source(self) -> bool:
        return False

    async def fetch_official(
        self, http: ResilientHttpClient, *, now: datetime, request_timeout: float
    ) -> OfficialSnapshot:
        raise NotImplementedError(f"{self.platform_id} has no structured official source")


class SyntheticOnlyAdapter(PlatformAdapter):
    """For platforms without a documented, machine-readable status source.

    Status, components and (detected) incidents come exclusively from synthetic checks
    declared in the catalog; the descriptor states the resulting limitations.
    """
