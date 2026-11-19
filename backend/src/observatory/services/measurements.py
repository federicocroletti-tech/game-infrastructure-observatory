"""Store synthetic measurements, enriched server-side from the check and probe registry."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.db.models import HealthCheck, MetricMeasurement, Probe
from observatory.monitoring.models import CheckResult
from observatory.services.probes import ProbeIdentity
from observatory.timeutils import utcnow

MAX_CLOCK_SKEW = timedelta(minutes=5)


@dataclass(slots=True)
class StoreReport:
    accepted: int = 0
    rejected: list[tuple[int, str]] = field(default_factory=list)


async def store_results(
    session: AsyncSession,
    probe: ProbeIdentity,
    results: Sequence[CheckResult],
    *,
    oldest_accepted: datetime | None = None,
    now: datetime | None = None,
) -> StoreReport:
    """Insert measurements. Platform, component, category and *region* come from the registry,
    never from the payload. Unknown checks and implausible timestamps are rejected."""
    now = now or utcnow()
    report = StoreReport()
    if not results:
        return report
    checks = {
        check.id: check
        for check in await session.scalars(
            select(HealthCheck).where(HealthCheck.id.in_({r.check_id for r in results}))
        )
    }
    rows: list[dict[str, object]] = []
    for index, result in enumerate(results):
        check = checks.get(result.check_id)
        if check is None:
            report.rejected.append((index, f"unknown check {result.check_id!r}"))
            continue
        if result.measured_at > now + MAX_CLOCK_SKEW:
            report.rejected.append((index, "measured_at is in the future"))
            continue
        if oldest_accepted is not None and result.measured_at < oldest_accepted:
            report.rejected.append((index, "measured_at is older than the retention window"))
            continue
        rows.append(
            {
                "check_id": check.id,
                "platform_id": check.platform_id,
                "component_id": check.component_id,
                "category": check.category,
                "probe_id": probe.id,
                "region_id": probe.region_id,
                "measured_at": result.measured_at,
                "target": result.target,
                "outcome": result.outcome,
                "success": result.outcome.is_success,
                "http_status": result.http_status,
                "dns_ms": result.dns_ms,
                "connect_ms": result.connect_ms,
                "tls_ms": result.tls_ms,
                "ttfb_ms": result.ttfb_ms,
                "total_ms": result.total_ms,
                "error_type": result.error_type,
                "error_message": result.error_message,
                "attempts": result.attempts,
                "redirect_count": result.redirect_count,
                "response_bytes": result.response_bytes,
                "resolved_ip": result.resolved_ip,
            }
        )
    if rows:
        await session.execute(insert(MetricMeasurement), rows)
        report.accepted = len(rows)
    await session.execute(update(Probe).where(Probe.id == probe.id).values(last_seen_at=now))
    return report
