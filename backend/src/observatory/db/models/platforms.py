from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from observatory.db.base import Base, TimestampMixin, enum_type
from observatory.domain.enums import ComponentCategory, ComponentSource, HealthStatus, SourceKind
from observatory.domain.i18n import LocalizedText


class Platform(TimestampMixin, Base):
    """A monitored gaming platform and the latest state of its official source (if any)."""

    __tablename__ = "platforms"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    vendor: Mapped[str] = mapped_column(String(128))
    homepage_url: Mapped[str] = mapped_column(String(512))
    official_status_page_url: Mapped[str | None] = mapped_column(String(512))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)

    source_kind: Mapped[SourceKind] = mapped_column(enum_type(SourceKind, "source_kind"))
    source_name: Mapped[str] = mapped_column(String(256))
    source_url: Mapped[str | None] = mapped_column(String(512))
    source_documentation_url: Mapped[str | None] = mapped_column(String(512))
    limitations: Mapped[list[LocalizedText]] = mapped_column(JSONB, default=list)
    uncovered_categories: Mapped[dict[str, LocalizedText]] = mapped_column(JSONB, default=dict)

    official_status: Mapped[HealthStatus | None] = mapped_column(
        enum_type(HealthStatus, "official_status")
    )
    official_status_raw: Mapped[str | None] = mapped_column(String(64))
    official_description: Mapped[str | None] = mapped_column(String(256))
    official_updated_at: Mapped[datetime | None]
    last_poll_at: Mapped[datetime | None]
    last_poll_success_at: Mapped[datetime | None]
    last_poll_error: Mapped[str | None] = mapped_column(Text)

    components: Mapped[list[Component]] = relationship(
        back_populates="platform", lazy="raise", order_by="Component.position"
    )


class Component(TimestampMixin, Base):
    """A service component, either published by the official source or defined by the catalog."""

    __tablename__ = "components"
    __table_args__ = (UniqueConstraint("platform_id", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[str] = mapped_column(
        ForeignKey("platforms.id", ondelete="CASCADE"), index=True
    )
    # Stable identity: "official:<external id>" or "synthetic:<catalog key>".
    key: Mapped[str] = mapped_column(String(160))
    source: Mapped[ComponentSource] = mapped_column(enum_type(ComponentSource, "source"))
    external_id: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(256))
    name_i18n: Mapped[LocalizedText | None] = mapped_column(JSONB)
    group_name: Mapped[str | None] = mapped_column(String(256))
    category: Mapped[ComponentCategory] = mapped_column(enum_type(ComponentCategory, "category"))
    description: Mapped[str | None] = mapped_column(Text)
    description_i18n: Mapped[LocalizedText | None] = mapped_column(JSONB)
    position: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    official_status: Mapped[HealthStatus | None] = mapped_column(
        enum_type(HealthStatus, "official_status")
    )
    official_status_raw: Mapped[str | None] = mapped_column(String(64))
    official_status_changed_at: Mapped[datetime | None]

    platform: Mapped[Platform] = relationship(back_populates="components", lazy="raise")


class ComponentStatusEvent(Base):
    """Official status transitions of a component (only changes are stored)."""

    __tablename__ = "component_status_events"
    __table_args__ = (
        Index("ix_component_status_events_component_observed", "component_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"))
    status: Mapped[HealthStatus] = mapped_column(enum_type(HealthStatus, "status"))
    status_raw: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime]
    source_updated_at: Mapped[datetime | None]
