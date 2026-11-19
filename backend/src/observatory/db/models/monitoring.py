from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from observatory.db.base import Base, TimestampMixin, enum_type
from observatory.domain.enums import CheckOutcome, ComponentCategory
from observatory.domain.i18n import LocalizedText


class HealthCheck(TimestampMixin, Base):
    """Definition of a synthetic check, synchronised from the TOML catalog."""

    __tablename__ = "health_checks"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    platform_id: Mapped[str] = mapped_column(
        ForeignKey("platforms.id", ondelete="CASCADE"), index=True
    )
    component_id: Mapped[int | None] = mapped_column(
        ForeignKey("components.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(256))
    name_i18n: Mapped[LocalizedText] = mapped_column(JSONB)
    category: Mapped[ComponentCategory] = mapped_column(enum_type(ComponentCategory, "category"))
    url: Mapped[str] = mapped_column(String(1024))
    method: Mapped[str] = mapped_column(String(8))
    expected_statuses: Mapped[list[int]] = mapped_column(JSONB)
    follow_redirects: Mapped[bool] = mapped_column(default=True, server_default=true())
    timeout_seconds: Mapped[float] = mapped_column(Float)
    interval_seconds: Mapped[int] = mapped_column(Integer)
    assertions: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    verifies: Mapped[LocalizedText] = mapped_column(JSONB)
    limitations: Mapped[list[LocalizedText]] = mapped_column(JSONB, default=list)
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())


class MetricMeasurement(Base):
    """One execution of a synthetic check by one probe (high-frequency, short retention)."""

    __tablename__ = "metric_measurements"
    __table_args__ = (
        Index("ix_metric_measurements_check_time", "check_id", "measured_at"),
        Index("ix_metric_measurements_platform_time", "platform_id", "measured_at"),
        Index("ix_metric_measurements_region_time", "region_id", "measured_at"),
        Index("ix_metric_measurements_probe_time", "probe_id", "measured_at"),
        Index("ix_metric_measurements_time_brin", "measured_at", postgresql_using="brin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    check_id: Mapped[str] = mapped_column(ForeignKey("health_checks.id", ondelete="CASCADE"))
    platform_id: Mapped[str] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    component_id: Mapped[int | None] = mapped_column(
        ForeignKey("components.id", ondelete="SET NULL")
    )
    category: Mapped[ComponentCategory] = mapped_column(enum_type(ComponentCategory, "category"))
    probe_id: Mapped[str] = mapped_column(ForeignKey("probes.id", ondelete="RESTRICT"))
    region_id: Mapped[str] = mapped_column(ForeignKey("monitoring_regions.id", ondelete="RESTRICT"))
    measured_at: Mapped[datetime]
    target: Mapped[str] = mapped_column(String(1024))
    outcome: Mapped[CheckOutcome] = mapped_column(enum_type(CheckOutcome, "outcome"))
    success: Mapped[bool]
    http_status: Mapped[int | None] = mapped_column(SmallInteger)
    dns_ms: Mapped[float | None] = mapped_column(Float)
    connect_ms: Mapped[float | None] = mapped_column(Float)
    tls_ms: Mapped[float | None] = mapped_column(Float)
    ttfb_ms: Mapped[float | None] = mapped_column(Float)
    total_ms: Mapped[float | None] = mapped_column(Float)
    error_type: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(1024))
    attempts: Mapped[int] = mapped_column(SmallInteger, default=1)
    redirect_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    response_bytes: Mapped[int | None] = mapped_column(Integer)
    resolved_ip: Mapped[str | None] = mapped_column(String(64))


class MetricRollupHourly(TimestampMixin, Base):
    """Hourly aggregate per check and probe, kept much longer than raw measurements."""

    __tablename__ = "metric_rollups_hourly"
    __table_args__ = (
        UniqueConstraint("bucket_start", "check_id", "probe_id"),
        Index("ix_metric_rollups_hourly_platform_bucket", "platform_id", "bucket_start"),
        Index("ix_metric_rollups_hourly_region_bucket", "region_id", "bucket_start"),
        Index("ix_metric_rollups_hourly_check_bucket", "check_id", "bucket_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    bucket_start: Mapped[datetime]
    check_id: Mapped[str] = mapped_column(ForeignKey("health_checks.id", ondelete="CASCADE"))
    platform_id: Mapped[str] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    category: Mapped[ComponentCategory] = mapped_column(enum_type(ComponentCategory, "category"))
    probe_id: Mapped[str] = mapped_column(ForeignKey("probes.id", ondelete="RESTRICT"))
    region_id: Mapped[str] = mapped_column(ForeignKey("monitoring_regions.id", ondelete="RESTRICT"))
    sample_count: Mapped[int] = mapped_column(Integer)
    success_count: Mapped[int] = mapped_column(Integer)
    failure_count: Mapped[int] = mapped_column(Integer)
    inconclusive_count: Mapped[int] = mapped_column(Integer)
    outcome_counts: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)
    latency_sample_count: Mapped[int] = mapped_column(Integer, default=0)
    latency_avg_ms: Mapped[float | None] = mapped_column(Float)
    latency_p50_ms: Mapped[float | None] = mapped_column(Float)
    latency_p95_ms: Mapped[float | None] = mapped_column(Float)
    latency_max_ms: Mapped[float | None] = mapped_column(Float)
