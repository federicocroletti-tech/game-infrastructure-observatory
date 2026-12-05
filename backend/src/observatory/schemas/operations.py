"""Regions, probes, health and administration schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from observatory.catalog.schema import CheckSpec
from observatory.domain.enums import ProbeKind
from observatory.domain.i18n import LocalizedText
from observatory.monitoring.models import CheckResult
from observatory.schemas.common import ApiModel

ProbeActivity = Literal["active", "stale", "never_seen", "disabled"]


class ProbeOut(ApiModel):
    id: str
    name: str
    kind: ProbeKind
    region_id: str
    enabled: bool
    last_seen_at: datetime | None
    activity: ProbeActivity


class RegionOut(ApiModel):
    id: str
    name: LocalizedText
    active_probes: int
    coverage: Literal["active", "no_active_probe"]
    probes: list[ProbeOut]


class ProbeSelfOut(ApiModel):
    id: str
    name: str
    region_id: str


class ProbeChecksOut(ApiModel):
    items: list[CheckSpec]


class MeasurementBatchIn(ApiModel):
    measurements: list[CheckResult] = Field(min_length=1, max_length=500)


class RejectedMeasurement(ApiModel):
    index: int
    reason: str


class MeasurementBatchOut(ApiModel):
    accepted: int
    rejected: list[RejectedMeasurement]


class ProbeCreateIn(ApiModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    region_id: str = Field(max_length=32)
    name: str = Field(min_length=1, max_length=128)


class ProbeUpdateIn(ApiModel):
    enabled: bool


class ProbeTokenOut(ApiModel):
    probe: ProbeOut
    token: str = Field(description="Shown only once: store it as the agent's AGENT_TOKEN")


class JobHealthOut(ApiModel):
    name: str
    expected_interval_seconds: int
    last_success_at: datetime | None
    last_finished_at: datetime | None
    last_error: str | None
    run_count: int
    failure_count: int
    overdue: bool


class ComponentHealthOut(ApiModel):
    status: Literal["ok", "degraded", "down", "not_started"]
    detail: str | None = None


class HealthOut(ApiModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    time: datetime
    database: ComponentHealthOut
    worker: ComponentHealthOut
    jobs: list[JobHealthOut]


class CollectOut(ApiModel):
    probe_id: str
    region_id: str
    runtime_region: str | None = Field(
        description="Hosting region the checks ran from, verified against region_id"
    )
    checks: int
    accepted: int
    rejected: int
    outcomes: dict[str, int]
    duration_ms: float
