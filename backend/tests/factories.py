"""Builders for database-backed tests."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.epic_games import EPIC_CATEGORY_RULES
from observatory.adapters.registry import build_adapters
from observatory.adapters.statuspage import parse_statuspage
from observatory.catalog.schema import load_catalog
from observatory.config import DEFAULT_CATALOG_PATH, Settings
from observatory.domain.enums import CheckOutcome
from observatory.monitoring.models import CheckResult
from observatory.services.catalog_sync import sync_catalog
from observatory.services.measurements import store_results
from observatory.services.official_ingest import apply_official_snapshot
from observatory.services.probes import ProbeIdentity, ensure_embedded_probe
from tests.helpers import load_fixture

EMBEDDED = ProbeIdentity("local-1", "europe")


def make_settings(database_url: str = "postgresql://unused", **overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": database_url,
        "probe_id": "local-1",
        "probe_region": "europe",
        "api_rate_limit_per_minute": 0,
        "log_format": "console",
    }
    values.update(overrides)
    return Settings.model_validate(values)


async def seed_catalog(factory: async_sessionmaker[AsyncSession]) -> None:
    async with factory() as session, session.begin():
        await sync_catalog(session, build_adapters(), load_catalog(DEFAULT_CATALOG_PATH))
        await ensure_embedded_probe(session, make_settings())


async def seed_epic(factory: async_sessionmaker[AsyncSession], fetched_at: datetime) -> None:
    snapshot = parse_statuspage(
        base_url="https://status.epicgames.com",
        summary=load_fixture("statuspage_summary.json"),
        incidents=load_fixture("statuspage_incidents.json"),
        maintenances=load_fixture("statuspage_maintenances.json"),
        rules=EPIC_CATEGORY_RULES,
        fetched_at=fetched_at,
        http_status=200,
        attempts=3,
        duration_ms=150.0,
    )
    async with factory() as session, session.begin():
        await apply_official_snapshot(session, "epic-games", snapshot, started_at=fetched_at)


async def add_samples(
    factory: async_sessionmaker[AsyncSession],
    check_id: str,
    samples: Sequence[tuple[CheckOutcome, float | None, datetime]],
    probe: ProbeIdentity = EMBEDDED,
) -> None:
    results = [
        CheckResult(
            check_id=check_id,
            measured_at=moment,
            target=f"https://example.invalid/{check_id}",
            outcome=outcome,
            http_status=200 if outcome is CheckOutcome.SUCCESS else None,
            total_ms=total_ms,
        )
        for outcome, total_ms, moment in samples
    ]
    async with factory() as session, session.begin():
        report = await store_results(session, probe, results, now=max(m for *_, m in samples))
    assert not report.rejected, report.rejected


def minutes_ago(now: datetime, *minutes: float) -> list[datetime]:
    return [now - timedelta(minutes=m) for m in minutes]
