from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from observatory.db.base import Base


class SourcePoll(Base):
    """History of requests to official sources: evidence for freshness and source outages."""

    __tablename__ = "source_polls"
    __table_args__ = (Index("ix_source_polls_platform_started", "platform_id", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    platform_id: Mapped[str] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime]
    success: Mapped[bool]
    http_status: Mapped[int | None] = mapped_column(SmallInteger)
    duration_ms: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=1)
    error_message: Mapped[str | None] = mapped_column(Text)


class JobHeartbeat(Base):
    """Last execution of each periodic worker job, used by the health endpoint."""

    __tablename__ = "job_heartbeats"

    name: Mapped[str] = mapped_column(String(128), primary_key=True)
    expected_interval_seconds: Mapped[int] = mapped_column(Integer)
    last_started_at: Mapped[datetime | None]
    last_finished_at: Mapped[datetime | None]
    last_success_at: Mapped[datetime | None]
    last_duration_ms: Mapped[float | None] = mapped_column(Float)
    last_error: Mapped[str | None] = mapped_column(Text)
    run_count: Mapped[int] = mapped_column(BigInteger, default=0)
    failure_count: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
