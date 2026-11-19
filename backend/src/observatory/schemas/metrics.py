from __future__ import annotations

from datetime import datetime
from typing import Literal

from observatory.domain.i18n import LocalizedText
from observatory.schemas.common import ApiModel

GroupBy = Literal["platform", "check", "category", "region", "probe"]
MetricSource = Literal["raw", "hourly_rollup"]


class MetricsMeta(ApiModel):
    start: datetime
    end: datetime
    bucket_seconds: int
    group_by: GroupBy
    source: MetricSource
    approximate_percentiles: bool
    notes: list[LocalizedText]


class LatencyPoint(ApiModel):
    t: datetime
    avg_ms: float | None
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None
    samples: int


class LatencySummary(ApiModel):
    avg_ms: float | None
    p50_ms: float | None
    p95_ms: float | None
    samples: int


class LatencySeries(ApiModel):
    key: str
    label: LocalizedText
    points: list[LatencyPoint]
    summary: LatencySummary


class LatencyResponse(ApiModel):
    meta: MetricsMeta
    series: list[LatencySeries]


class AvailabilityPoint(ApiModel):
    t: datetime
    availability_pct: float | None
    success: int
    failure: int
    inconclusive: int


class AvailabilitySummary(ApiModel):
    availability_pct: float | None
    success: int
    failure: int
    inconclusive: int


class AvailabilitySeries(ApiModel):
    key: str
    label: LocalizedText
    points: list[AvailabilityPoint]
    summary: AvailabilitySummary


class AvailabilityResponse(ApiModel):
    meta: MetricsMeta
    series: list[AvailabilitySeries]


class ErrorPoint(ApiModel):
    t: datetime
    total: int
    failures: int
    failure_rate_pct: float | None
    by_outcome: dict[str, int]


class ErrorSummary(ApiModel):
    total: int
    failures: int
    inconclusive: int
    failure_rate_pct: float | None
    by_outcome: dict[str, int]


class ErrorSeries(ApiModel):
    key: str
    label: LocalizedText
    points: list[ErrorPoint]
    summary: ErrorSummary


class ErrorsResponse(ApiModel):
    meta: MetricsMeta
    series: list[ErrorSeries]
