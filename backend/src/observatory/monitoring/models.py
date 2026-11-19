"""Result of one synthetic check execution (also the payload remote probes send)."""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from observatory.catalog.schema import CHECK_ID_PATTERN
from observatory.domain.enums import CheckOutcome

_MAX_MS = 600_000.0


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    check_id: str = Field(pattern=CHECK_ID_PATTERN)
    measured_at: AwareDatetime
    target: str = Field(max_length=1024)
    outcome: CheckOutcome
    http_status: int | None = Field(None, ge=100, le=599)
    dns_ms: float | None = Field(None, ge=0, le=_MAX_MS)
    connect_ms: float | None = Field(None, ge=0, le=_MAX_MS)
    tls_ms: float | None = Field(None, ge=0, le=_MAX_MS)
    ttfb_ms: float | None = Field(None, ge=0, le=_MAX_MS)
    total_ms: float | None = Field(None, ge=0, le=_MAX_MS)
    error_type: str | None = Field(None, max_length=64)
    error_message: str | None = Field(None, max_length=1024)
    attempts: int = Field(1, ge=1, le=10)
    redirect_count: int = Field(0, ge=0, le=20)
    response_bytes: int | None = Field(None, ge=0)
    resolved_ip: str | None = Field(None, max_length=64)
