from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from observatory.adapters.base import OfficialSnapshot
from observatory.adapters.epic_games import EPIC_CATEGORY_RULES
from observatory.adapters.registry import build_adapters
from observatory.adapters.statuspage import parse_statuspage
from observatory.db.models import (
    ComponentStatusEvent,
    Incident,
    IncidentUpdate,
    Platform,
    SourcePoll,
)
from observatory.domain.enums import HealthStatus
from observatory.domain.incidents import NO_LONGER_LISTED
from observatory.services.catalog_sync import sync_platforms
from observatory.services.official_ingest import apply_official_snapshot, record_poll_failure
from tests.helpers import load_fixture

pytestmark = [pytest.mark.anyio, pytest.mark.db]
NOW = datetime(2026, 11, 18, 22, 40, tzinfo=UTC)


def snapshot(**overrides: object) -> OfficialSnapshot:
    arguments: dict[str, object] = {
        "base_url": "https://status.epicgames.com",
        "summary": load_fixture("statuspage_summary.json"),
        "incidents": load_fixture("statuspage_incidents.json"),
        "maintenances": load_fixture("statuspage_maintenances.json"),
        "rules": EPIC_CATEGORY_RULES,
        "fetched_at": NOW,
        "http_status": 200,
        "attempts": 3,
        "duration_ms": 120.0,
    }
    arguments.update(overrides)
    return parse_statuspage(**arguments)  # type: ignore[arg-type]


async def scalar_count(session: AsyncSession, model: type[object]) -> int:
    return int(await session.scalar(select(func.count()).select_from(model)) or 0)


@pytest.fixture
async def platforms(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session, session.begin():
        await sync_platforms(session, build_adapters())


@pytest.mark.usefixtures("platforms")
async def test_snapshot_is_persisted(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session, session.begin():
        stats = await apply_official_snapshot(session, "epic-games", snapshot(), started_at=NOW)
    assert (stats.components, stats.status_changes, stats.incidents) == (5, 5, 4)

    async with session_factory() as session:
        platform = await session.get(Platform, "epic-games")
        assert platform is not None
        assert platform.official_status is HealthStatus.DEGRADED
        assert platform.last_poll_success_at == NOW
        active = await session.scalar(
            select(Incident)
            .where(Incident.external_id == "inc-active")
            .options(selectinload(Incident.components), selectinload(Incident.updates))
        )
        assert active is not None
        assert active.is_active
        assert [component.name for component in active.components] == ["Matchmaking"]
        assert len(active.updates) == 2
        assert await scalar_count(session, SourcePoll) == 1


@pytest.mark.usefixtures("platforms")
async def test_reingesting_is_idempotent_and_records_only_changes(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    first = snapshot()
    async with session_factory() as session, session.begin():
        await apply_official_snapshot(session, "epic-games", first, started_at=NOW)

    later = NOW + timedelta(minutes=2)
    components = tuple(
        replace(c, status=HealthStatus.OPERATIONAL, status_raw="operational")
        if c.external_id == "c-fn-mm"
        else c
        for c in first.components
    )
    async with session_factory() as session, session.begin():
        stats = await apply_official_snapshot(
            session,
            "epic-games",
            replace(first, components=components, fetched_at=later),
            started_at=later,
        )
    assert (stats.status_changes, stats.updates_added) == (1, 0)

    async with session_factory() as session:
        assert await scalar_count(session, ComponentStatusEvent) == 6
        assert await scalar_count(session, Incident) == 4
        assert await scalar_count(session, IncidentUpdate) == 7


@pytest.mark.usefixtures("platforms")
async def test_incident_withdrawn_by_the_source_is_closed_without_inventing_an_end(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session, session.begin():
        await apply_official_snapshot(session, "epic-games", snapshot(), started_at=NOW)

    summary = load_fixture("statuspage_summary.json")
    summary["incidents"] = []
    history = load_fixture("statuspage_incidents.json")
    history["incidents"] = [i for i in history["incidents"] if i["id"] != "inc-active"]
    async with session_factory() as session, session.begin():
        stats = await apply_official_snapshot(
            session, "epic-games", snapshot(summary=summary, incidents=history), started_at=NOW
        )
    assert stats.incidents_closed == 1

    async with session_factory() as session:
        incident = await session.scalar(
            select(Incident).where(Incident.external_id == "inc-active")
        )
        assert incident is not None
        assert (incident.is_active, incident.status, incident.resolved_at) == (
            False,
            NO_LONGER_LISTED,
            None,
        )


@pytest.mark.usefixtures("platforms")
async def test_poll_failure_keeps_last_known_state(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session, session.begin():
        await apply_official_snapshot(session, "epic-games", snapshot(), started_at=NOW)
    async with session_factory() as session, session.begin():
        await record_poll_failure(
            session,
            "epic-games",
            started_at=NOW + timedelta(minutes=2),
            finished_at=NOW + timedelta(minutes=2, seconds=10),
            error="HTTP 503",
            http_status=503,
            attempts=4,
            duration_ms=10_000,
        )
    async with session_factory() as session:
        platform = await session.get(Platform, "epic-games")
        assert platform is not None
        assert platform.official_status is HealthStatus.DEGRADED
        assert platform.last_poll_success_at == NOW
        assert platform.last_poll_error == "HTTP 503"
        polls = (await session.scalars(select(SourcePoll.success).order_by(SourcePoll.id))).all()
        assert list(polls) == [True, False]
