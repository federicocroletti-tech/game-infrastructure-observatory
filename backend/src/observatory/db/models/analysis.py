from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Float, ForeignKey, Identity, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from observatory.db.base import Base, TimestampMixin, enum_type
from observatory.domain.enums import AnalysisScope, ConfidenceLevel, Severity
from observatory.domain.i18n import LocalizedText


class AnalysisResult(TimestampMixin, Base):
    """A finding of the correlation engine with its evidence, hypotheses and confidence.

    A persistent anomaly keeps the same row (identified by ``fingerprint``) while active;
    ``resolved_at`` is set when the engine no longer observes it.
    """

    __tablename__ = "analysis_results"
    __table_args__ = (
        Index(
            "uq_analysis_results_active_fingerprint",
            "fingerprint",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
        Index("ix_analysis_results_platform_detected", "platform_id", "first_detected_at"),
        Index("ix_analysis_results_last_detected", "last_detected_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(200))
    rule: Mapped[str] = mapped_column(String(64))
    scope: Mapped[AnalysisScope] = mapped_column(enum_type(AnalysisScope, "scope"))
    platform_id: Mapped[str | None] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    severity: Mapped[Severity] = mapped_column(enum_type(Severity, "severity"))
    confidence: Mapped[ConfidenceLevel] = mapped_column(enum_type(ConfidenceLevel, "confidence"))
    confidence_score: Mapped[float] = mapped_column(Float)
    title: Mapped[LocalizedText] = mapped_column(JSONB)
    summary: Mapped[LocalizedText] = mapped_column(JSONB)
    symptoms: Mapped[list[LocalizedText]] = mapped_column(JSONB, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    possible_causes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_information: Mapped[list[LocalizedText]] = mapped_column(JSONB, default=list)
    correlation_note: Mapped[LocalizedText | None] = mapped_column(JSONB)
    affected_categories: Mapped[list[str]] = mapped_column(JSONB, default=list)
    affected_checks: Mapped[list[str]] = mapped_column(JSONB, default=list)
    platforms_involved: Mapped[list[str]] = mapped_column(JSONB, default=list)
    regions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    probes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    related_incident_ids: Mapped[list[int]] = mapped_column(JSONB, default=list)
    detected_incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL")
    )
    window_start: Mapped[datetime]
    window_end: Mapped[datetime]
    first_detected_at: Mapped[datetime]
    last_detected_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]
