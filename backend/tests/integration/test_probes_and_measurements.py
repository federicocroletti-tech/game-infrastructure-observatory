from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.registry import build_adapters
from observatory.catalog.schema import load_catalog
from observatory.config import DEFAULT_CATALOG_PATH, Settings
from observatory.db.models import JobHeartbeat, MetricMeasurement, Probe
from observatory.domain.enums import CheckOutcome, ComponentCategory, ProbeKind
from observatory.monitoring.models import CheckResult
from observatory.services.catalog_sync import sync_catalog
from observatory.services.measurements import store_results
from observatory.services.probes import (
    ProbeConfigurationError,
    ProbeIdentity,
    authenticate_probe,
    ensure_embedded_probe,
    register_remote_probe,
    rotate_probe_token,
)
from observatory.timeutils import utcnow
from observatory.worker.jobs import database_recorder
from observatory.worker.scheduler import JobRunner, JobSpec

pytestmark = [pytest.mark.anyio, pytest.mark.db]


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql://unused",
        "probe_id": "local-1",
        "probe_region": "europe",
    }
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.fixture
async def catalog_loaded(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session, session.begin():
        await sync_catalog(session, build_adapters(), load_catalog(DEFAULT_CATALOG_PATH))


async def test_embedded_probe_requires_an_explicit_known_region(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        with pytest.raises(ProbeConfigurationError, match="PROBE_REGION"):
            await ensure_embedded_probe(session, settings(probe_region=None))
        with pytest.raises(ProbeConfigurationError, match="unknown region"):
            await ensure_embedded_probe(session, settings(probe_region="antarctica"))


async def test_embedded_probe_cannot_change_region(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session, session.begin():
        identity = await ensure_embedded_probe(session, settings())
    assert identity == ProbeIdentity("local-1", "europe")
    async with session_factory() as session:
        with pytest.raises(ProbeConfigurationError, match="cannot be re-attributed"):
            await ensure_embedded_probe(session, settings(probe_region="asia"))


async def test_remote_probe_token_lifecycle(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session, session.begin():
        probe, token = await register_remote_probe(
            session, probe_id="na-east-1", region_id="north-america", name="NA East"
        )
        assert probe.kind is ProbeKind.REMOTE
        assert probe.token_hash != token
    async with session_factory() as session, session.begin():
        authenticated = await authenticate_probe(session, token)
        assert authenticated is not None
        assert authenticated.region_id == "north-america"
        new_token = await rotate_probe_token(session, authenticated)
    async with session_factory() as session:
        assert await authenticate_probe(session, token) is None
        assert await authenticate_probe(session, new_token) is not None


@pytest.mark.usefixtures("catalog_loaded")
async def test_measurements_are_enriched_server_side(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session, session.begin():
        await register_remote_probe(session, probe_id="asia-1", region_id="asia", name="Asia")
    now = utcnow()
    results = [
        CheckResult(
            check_id="steam.web-api",
            measured_at=now,
            target="https://api.steampowered.com/ISteamWebAPIUtil/GetServerInfo/v1/",
            outcome=CheckOutcome.SUCCESS,
            http_status=200,
            total_ms=120.5,
        ),
        CheckResult(
            check_id="nintendo.web",
            measured_at=now,
            target="https://example.com/",
            outcome=CheckOutcome.SUCCESS,
        ),
        CheckResult(
            check_id="steam.store",
            measured_at=now + timedelta(hours=1),
            target="https://store.steampowered.com/",
            outcome=CheckOutcome.SUCCESS,
        ),
    ]
    async with session_factory() as session, session.begin():
        report = await store_results(session, ProbeIdentity("asia-1", "asia"), results, now=now)
    assert report.accepted == 1
    assert [reason for _, reason in report.rejected] == [
        "unknown check 'nintendo.web'",
        "measured_at is in the future",
    ]
    async with session_factory() as session:
        stored = (await session.scalars(select(MetricMeasurement))).one()
        assert (stored.platform_id, stored.category, stored.region_id, stored.probe_id) == (
            "steam",
            ComponentCategory.API,
            "asia",
            "asia-1",
        )
        assert stored.success
        probe = await session.get(Probe, "asia-1")
        assert probe is not None
        assert probe.last_seen_at == now


async def test_job_heartbeats_track_runs_and_failures(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async def ok() -> None:
        return None

    async def broken() -> None:
        raise RuntimeError("source unreachable")

    runner = JobRunner(database_recorder(session_factory))
    assert await runner.run_once(JobSpec("job:a", 60, ok))
    assert not await runner.run_once(JobSpec("job:a", 60, broken))
    async with session_factory() as session:
        heartbeat = await session.get(JobHeartbeat, "job:a")
        assert heartbeat is not None
        assert (heartbeat.run_count, heartbeat.failure_count) == (2, 1)
        assert heartbeat.last_error is not None
        assert "source unreachable" in heartbeat.last_error
        assert heartbeat.last_success_at is not None  # preserved from the first run
