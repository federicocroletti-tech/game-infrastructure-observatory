from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Identity,
    Index,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from observatory.db.base import Base, TimestampMixin, enum_type
from observatory.db.models.platforms import Component
from observatory.domain.enums import IncidentImpact, IncidentKind, IncidentSource
from observatory.domain.i18n import LocalizedText

incident_components = Table(
    "incident_components",
    Base.metadata,
    Column("incident_id", ForeignKey("incidents.id", ondelete="CASCADE"), primary_key=True),
    Column("component_id", ForeignKey("components.id", ondelete="CASCADE"), primary_key=True),
)


class Incident(TimestampMixin, Base):
    """An incident or maintenance, either official or detected by synthetic monitoring."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("platform_id", "source", "external_id"),
        Index("ix_incidents_platform_started", "platform_id", "started_at"),
        Index("ix_incidents_started", "started_at"),
        Index("ix_incidents_active", "platform_id", postgresql_where=text("is_active")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[str] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    source: Mapped[IncidentSource] = mapped_column(enum_type(IncidentSource, "source"))
    kind: Mapped[IncidentKind] = mapped_column(enum_type(IncidentKind, "kind"))
    external_id: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(512))
    title_i18n: Mapped[LocalizedText | None] = mapped_column(JSONB)
    # Status as published by the source (investigating, identified, monitoring, resolved,
    # postmortem, scheduled, in_progress, verifying, completed) or detected/recovered.
    status: Mapped[str] = mapped_column(String(32))
    impact: Mapped[IncidentImpact] = mapped_column(enum_type(IncidentImpact, "impact"))
    is_active: Mapped[bool] = mapped_column(default=False, server_default=false())
    started_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]
    scheduled_for: Mapped[datetime | None]
    scheduled_until: Mapped[datetime | None]
    source_updated_at: Mapped[datetime | None]
    url: Mapped[str | None] = mapped_column(String(512))
    last_seen_at: Mapped[datetime]

    updates: Mapped[list[IncidentUpdate]] = relationship(
        back_populates="incident",
        lazy="raise",
        order_by="IncidentUpdate.published_at.desc()",
        cascade="all, delete-orphan",
    )
    components: Mapped[list[Component]] = relationship(secondary=incident_components, lazy="raise")


class IncidentUpdate(Base):
    __tablename__ = "incident_updates"
    __table_args__ = (UniqueConstraint("incident_id", "external_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(32))
    body: Mapped[str] = mapped_column(Text)
    body_i18n: Mapped[LocalizedText | None] = mapped_column(JSONB)
    published_at: Mapped[datetime]

    incident: Mapped[Incident] = relationship(back_populates="updates", lazy="raise")
