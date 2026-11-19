"""Shared response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from observatory.domain.enums import Freshness, HealthStatus, StatusBasis
from observatory.domain.i18n import LocalizedText


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](ApiModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorBody(ApiModel):
    code: str
    message: str
    request_id: str | None = None
    details: Any | None = None


class ErrorResponse(ApiModel):
    error: ErrorBody


class StatusReadingOut(ApiModel):
    """A status together with how fresh it is and where it comes from."""

    status: HealthStatus
    freshness: Freshness
    basis: StatusBasis
    # When the underlying data was last confirmed (successful poll or latest sample).
    checked_at: datetime | None = None
    age_seconds: float | None = None


class LocalizedNote(ApiModel):
    text: LocalizedText
