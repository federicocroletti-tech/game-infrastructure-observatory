from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, SmallInteger, String, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from observatory.db.base import Base, TimestampMixin, enum_type
from observatory.domain.enums import ProbeKind
from observatory.domain.i18n import LocalizedText


class MonitoringRegion(Base):
    """Geographic area a probe runs in. Reference data seeded by migrations."""

    __tablename__ = "monitoring_regions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[LocalizedText] = mapped_column(JSONB)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    probes: Mapped[list[Probe]] = relationship(back_populates="region", lazy="raise")


class Probe(TimestampMixin, Base):
    """A measurement agent. Its region is fixed at registration and stamped on every sample."""

    __tablename__ = "probes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    region_id: Mapped[str] = mapped_column(
        ForeignKey("monitoring_regions.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[ProbeKind] = mapped_column(enum_type(ProbeKind, "kind"))
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # SHA-256 of the bearer token used by remote probes; never the token itself.
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    agent_version: Mapped[str | None] = mapped_column(String(32))
    last_seen_at: Mapped[datetime | None]

    region: Mapped[MonitoringRegion] = relationship(back_populates="probes", lazy="raise")
