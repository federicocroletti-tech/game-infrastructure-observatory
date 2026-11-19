from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from observatory.domain.enums import AnalysisScope, ConfidenceLevel, Severity
from observatory.domain.i18n import LocalizedText
from observatory.schemas.common import ApiModel


class EvidenceOut(ApiModel):
    kind: Literal["metric", "official", "observation", "absence"]
    text: LocalizedText
    metric: str | None = None
    value: float | None = None
    baseline: float | None = None
    unit: str | None = None
    check_id: str | None = None
    region_id: str | None = None


class CauseOut(ApiModel):
    text: LocalizedText
    likelihood: ConfidenceLevel


class ConfidenceOut(ApiModel):
    level: ConfidenceLevel
    score: float = Field(ge=0, le=1)


class FindingOut(ApiModel):
    id: int
    rule: str
    scope: AnalysisScope
    platform_id: str | None
    platforms_involved: list[str]
    severity: Severity
    confidence: ConfidenceOut
    title: LocalizedText
    summary: LocalizedText
    symptoms: list[LocalizedText]
    evidence: list[EvidenceOut]
    possible_causes: list[CauseOut]
    missing_information: list[LocalizedText]
    correlation_note: LocalizedText | None
    affected_categories: list[str]
    affected_checks: list[str]
    regions: list[str]
    probes: list[str]
    related_incident_ids: list[int]
    detected_incident_id: int | None
    window_start: datetime
    window_end: datetime
    first_detected_at: datetime
    last_detected_at: datetime
    resolved_at: datetime | None
    is_active: bool


class AnalysisPageOut(ApiModel):
    items: list[FindingOut]
    total: int
    limit: int
    offset: int
    last_run_at: datetime | None
