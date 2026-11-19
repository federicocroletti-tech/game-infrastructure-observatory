from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.api.app import create_app
from observatory.db.models import Incident, MetricMeasurement
from observatory.domain.enums import CheckOutcome, IncidentImpact, IncidentKind, IncidentSource
from observatory.timeutils import utcnow
from tests.factories import add_samples, make_settings, minutes_ago, seed_catalog, seed_epic

pytestmark = [pytest.mark.anyio, pytest.mark.db]
ADMIN_TOKEN = "admin-token-for-tests-0123456789"
Out = CheckOutcome


async def _client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


@pytest.fixture
async def client(
    migrated_database: str, session_factory: async_sessionmaker[AsyncSession]
) -> AsyncIterator[httpx.AsyncClient]:
    settings = make_settings(migrated_database, admin_api_token=ADMIN_TOKEN)
    async for item in _client(create_app(settings, configure_logs=False)):
        yield item


@pytest.fixture
async def seeded(session_factory: async_sessionmaker[AsyncSession]) -> None:
    await seed_catalog(session_factory)


async def test_liveness_and_health_before_the_worker_runs(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/health/live")).json() == {"status": "ok"}
    health = (await client.get("/api/v1/health")).json()
    assert health["database"]["status"] == "ok"
    assert health["worker"]["status"] == "not_started"
    assert health["status"] == "degraded"


@pytest.mark.usefixtures("seeded")
async def test_without_data_everything_is_unknown_never_operational(
    client: httpx.AsyncClient,
) -> None:
    overview = (await client.get("/api/v1/overview")).json()
    assert overview["platforms_monitored"] == 4
    assert overview["services"]["operational"] == 0
    assert overview["services"]["unknown"] == overview["services"]["total"] > 0
    for platform in overview["platforms"]:
        assert platform["effective"]["status"] == "unknown"
        assert platform["effective"]["freshness"] == "unavailable"


@pytest.mark.usefixtures("seeded")
async def test_official_and_synthetic_readings_are_kept_apart(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    now = utcnow()
    await seed_epic(session_factory, now)
    failures = [(Out.HTTP_ERROR, 90.0, moment) for moment in minutes_ago(now, 0.2, 1.2, 2.2)]
    await add_samples(session_factory, "epic-games.login", failures)
    await add_samples(session_factory, "epic-games.web", [(Out.SUCCESS, 300.0, now)])

    epic = (await client.get("/api/v1/platforms/epic-games")).json()
    assert epic["official"]["status"] == "degraded"  # page indicator "minor"
    assert epic["official"]["freshness"] == "live"
    assert epic["effective"]["basis"] == "official"
    login = next(c for c in epic["categories"] if c["category"] == "login")
    assert login["official"]["status"] == "operational"
    assert login["observed"]["status"] == "major_outage"
    assert login["divergent"] is True
    assert login["effective"]["basis"] == "official"
    attention = {c["name"]: c["reading"]["status"] for c in epic["attention_components"]}
    assert attention["Epic account sign-in page"] == "major_outage"
    assert attention["Lobbies"] == "partial_outage"


@pytest.mark.usefixtures("seeded")
async def test_stale_data_is_flagged_and_counted_as_stale(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    old = utcnow() - timedelta(minutes=20)
    await add_samples(session_factory, "xbox.web", [(Out.SUCCESS, 120.0, old)])
    xbox = (await client.get("/api/v1/platforms/xbox")).json()
    web = next(c for c in xbox["categories"] if c["category"] == "web")
    assert (web["effective"]["status"], web["effective"]["freshness"]) == ("operational", "stale")
    assert web["effective"]["age_seconds"] >= 1199
    assert xbox["component_counts"]["stale"] == 1
    assert xbox["component_counts"]["operational"] == 0


@pytest.mark.usefixtures("seeded")
async def test_inconclusive_samples_are_unknown_not_an_outage(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    now = utcnow()
    samples = [(Out.UNTRUSTED_CERTIFICATE, 150.0, m) for m in minutes_ago(now, 0, 1, 2, 3)]
    await add_samples(session_factory, "steam.store", samples)
    steam = (await client.get("/api/v1/platforms/steam")).json()
    web = next(c for c in steam["categories"] if c["category"] == "web")
    assert (web["effective"]["status"], web["effective"]["freshness"]) == ("unknown", "live")
    store = next(c for c in steam["attention_components"] if c["check_id"] == "steam.store")
    assert store["inconclusive_reason"] == "untrusted_certificate"
    assert steam["component_counts"]["major_outage"] == 0


@pytest.mark.usefixtures("seeded")
async def test_uncovered_categories_explain_why(client: httpx.AsyncClient) -> None:
    psn = (await client.get("/api/v1/platforms/playstation")).json()
    multiplayer = next(c for c in psn["categories"] if c["category"] == "multiplayer")
    assert multiplayer["effective"]["basis"] == "none"
    assert multiplayer["effective"]["status"] == "unknown"
    assert "multiplayer" in multiplayer["note"]["en"].lower()
    assert [c["category"] for c in psn["categories"][:4]] == ["web", "api", "login", "multiplayer"]


@pytest.mark.usefixtures("seeded")
async def test_components_filtering_and_pagination(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await seed_epic(session_factory, utcnow())
    page = (
        await client.get("/api/v1/platforms/epic-games/components?category=login&limit=1")
    ).json()
    assert page["total"] == 2  # official "Login" + synthetic sign-in check
    assert len(page["items"]) == 1
    official = (
        await client.get("/api/v1/platforms/epic-games/components?source=official&status=degraded")
    ).json()
    assert [c["name"] for c in official["items"]] == ["Matchmaking"]
    assert (await client.get("/api/v1/platforms/nintendo")).status_code == 404


@pytest.mark.usefixtures("seeded")
async def test_incident_lists_and_detail(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    now = utcnow()
    await seed_epic(session_factory, now)
    async with session_factory() as session, session.begin():
        session.add(
            Incident(
                platform_id="epic-games",
                source=IncidentSource.OFFICIAL,
                kind=IncidentKind.INCIDENT,
                external_id="backdated",
                title="Resolved before it started",
                status="resolved",
                impact=IncidentImpact.NONE,
                is_active=False,
                started_at=now - timedelta(hours=1),
                resolved_at=now - timedelta(hours=2),
                last_seen_at=now,
            )
        )

    active = (await client.get("/api/v1/incidents?state=active")).json()
    assert [i["title"] for i in active["items"]] == ["Fortnite matchmaking delays"]
    assert active["items"][0]["affected_categories"] == ["multiplayer"]
    upcoming = (await client.get("/api/v1/incidents?state=upcoming")).json()
    assert [i["kind"] for i in upcoming["items"]] == ["maintenance"]
    resolved = (await client.get("/api/v1/incidents?state=resolved&limit=10")).json()
    backdated = next(i for i in resolved["items"] if i["title"] == "Resolved before it started")
    assert backdated["timeline_consistent"] is False
    assert backdated["duration_seconds"] is None
    login_errors = next(i for i in resolved["items"] if i["title"] == "Login errors")
    assert login_errors["duration_seconds"] == 6780.0

    detail = (await client.get(f"/api/v1/incidents/{login_errors['id']}")).json()
    assert [u["status"] for u in detail["updates"]] == ["resolved", "monitoring", "identified"]
    assert detail["source_label"].startswith("Epic Games Public Status API")
    assert (await client.get("/api/v1/incidents/999999")).status_code == 404


@pytest.mark.usefixtures("seeded")
async def test_metrics_exclude_inconclusive_samples(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    now = utcnow().replace(second=0, microsecond=0)
    moments = minutes_ago(now, 50, 40, 30, 20, 10)
    await add_samples(
        session_factory,
        "steam.store",
        [
            (Out.SUCCESS, 100.0, moments[0]),
            (Out.SUCCESS, 200.0, moments[1]),
            (Out.SUCCESS, 300.0, moments[2]),
            (Out.TIMEOUT, 10_000.0, moments[3]),
            (Out.BLOCKED, 80.0, moments[4]),
        ],
    )
    window = {
        "from": (now - timedelta(hours=1)).isoformat(),
        "to": (now + timedelta(minutes=1)).isoformat(),
        "bucket_seconds": 3600,
    }
    availability = (await client.get("/api/v1/metrics/availability", params=window)).json()
    summary = availability["series"][0]["summary"]
    assert availability["series"][0]["key"] == "steam"
    assert (summary["availability_pct"], summary["inconclusive"]) == (75.0, 1)

    latency = (await client.get("/api/v1/metrics/latency", params=window)).json()
    assert latency["series"][0]["summary"]["p50_ms"] == 200.0
    assert latency["series"][0]["summary"]["samples"] == 3
    assert latency["meta"]["source"] == "raw"

    errors = (
        await client.get("/api/v1/metrics/errors", params={**window, "group_by": "check"})
    ).json()
    error_summary = errors["series"][0]["summary"]
    assert error_summary["by_outcome"] == {"timeout": 1, "blocked": 1}
    assert error_summary["failure_rate_pct"] == 25.0

    regional = (
        await client.get("/api/v1/metrics/latency", params={**window, "group_by": "region"})
    ).json()
    assert [s["label"]["it"] for s in regional["series"]] == ["Europa"]


async def test_metrics_input_validation(client: httpx.AsyncClient) -> None:
    naive = await client.get("/api/v1/metrics/latency", params={"from": "2026-11-01T00:00:00"})
    assert naive.status_code == 422
    inverted = await client.get(
        "/api/v1/metrics/latency",
        params={"from": "2026-11-02T00:00:00Z", "to": "2026-11-01T00:00:00Z"},
    )
    assert inverted.json()["error"]["code"] == "invalid_time_range"
    now = utcnow()
    too_dense = await client.get(
        "/api/v1/metrics/latency",
        params={
            "from": (now - timedelta(days=2)).isoformat(),
            "to": now.isoformat(),
            "bucket_seconds": 60,
        },
    )
    assert too_dense.json()["error"]["code"] == "invalid_metrics_range"
    beyond_raw_retention = await client.get(
        "/api/v1/metrics/latency",
        params={
            "from": (now - timedelta(days=60)).isoformat(),
            "to": now.isoformat(),
            "bucket_seconds": 900,
        },
    )
    assert "3600" in beyond_raw_retention.json()["error"]["message"]
    automatic = await client.get(
        "/api/v1/metrics/latency", params={"from": (now - timedelta(days=60)).isoformat()}
    )
    assert automatic.json()["meta"]["source"] == "hourly_rollup"
    assert automatic.json()["meta"]["approximate_percentiles"] is True


@pytest.mark.usefixtures("seeded")
async def test_regions_report_probe_coverage(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await add_samples(session_factory, "xbox.web", [(Out.SUCCESS, 100.0, utcnow())])
    regions = {r["id"]: r for r in (await client.get("/api/v1/regions")).json()}
    assert list(regions) == ["europe", "north-america", "asia", "south-america"]
    assert regions["europe"]["coverage"] == "active"
    assert regions["europe"]["probes"][0]["activity"] == "active"
    assert regions["asia"]["coverage"] == "no_active_probe"


@pytest.mark.usefixtures("seeded")
async def test_remote_probe_flow_cannot_spoof_its_region(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    admin = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
    assert (await client.get("/api/v1/admin/probes")).status_code == 401
    created = await client.post(
        "/api/v1/admin/probes",
        json={"id": "asia-tokyo-1", "region_id": "asia", "name": "Tokyo"},
        headers=admin,
    )
    assert created.status_code == 201
    probe_auth = {"Authorization": f"Bearer {created.json()['token']}"}
    duplicate = await client.post(
        "/api/v1/admin/probes",
        json={"id": "asia-tokyo-1", "region_id": "asia", "name": "Tokyo"},
        headers=admin,
    )
    assert duplicate.status_code == 409

    assert (await client.get("/api/v1/probes/me", headers=probe_auth)).json()["region_id"] == "asia"
    checks = (await client.get("/api/v1/probes/checks", headers=probe_auth)).json()["items"]
    assert len(checks) == 13
    measurement = {
        "check_id": "steam.web-api",
        "measured_at": utcnow().isoformat(),
        "target": checks[0]["url"],
        "outcome": "success",
        "total_ms": 210.0,
    }
    spoofed = await client.post(
        "/api/v1/probes/measurements",
        json={"measurements": [{**measurement, "region_id": "europe"}]},
        headers=probe_auth,
    )
    assert spoofed.status_code == 422
    accepted = await client.post(
        "/api/v1/probes/measurements", json={"measurements": [measurement]}, headers=probe_auth
    )
    assert accepted.json() == {"accepted": 1, "rejected": []}
    async with session_factory() as session:
        stored = (await session.scalars(select(MetricMeasurement))).one()
        assert (stored.region_id, stored.probe_id) == ("asia", "asia-tokyo-1")

    disabled = await client.patch(
        "/api/v1/admin/probes/asia-tokyo-1", json={"enabled": False}, headers=admin
    )
    assert disabled.json()["activity"] == "disabled"
    assert (await client.get("/api/v1/probes/me", headers=probe_auth)).status_code == 401


async def test_admin_api_is_disabled_without_a_token(migrated_database: str) -> None:
    app = create_app(make_settings(migrated_database), configure_logs=False)
    async for client in _client(app):
        response = await client.get(
            "/api/v1/admin/probes", headers={"Authorization": "Bearer anything"}
        )
        assert response.json()["error"]["code"] == "admin_api_disabled"


async def test_rate_limit_and_cors(migrated_database: str) -> None:
    settings = make_settings(
        migrated_database,
        api_rate_limit_per_minute=2,
        cors_allowed_origins="http://localhost:4200",
    )
    async for client in _client(create_app(settings, configure_logs=False)):
        origin = {"Origin": "http://localhost:4200"}
        for _ in range(2):
            assert (await client.get("/api/v1/regions", headers=origin)).status_code == 200
        limited = await client.get("/api/v1/regions", headers=origin)
        assert limited.status_code == 429
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.headers["access-control-allow-origin"] == "http://localhost:4200"
        assert limited.json()["error"]["code"] == "rate_limited"
        assert (await client.get("/api/v1/health/live")).status_code == 200
        foreign = await client.get("/api/v1/health/live", headers={"Origin": "https://evil.test"})
        assert "access-control-allow-origin" not in foreign.headers


async def test_database_outage_is_reported_as_503() -> None:
    settings = make_settings("postgresql://postgres@127.0.0.1:1/none", db_pool_size=1)
    async for client in _client(create_app(settings, configure_logs=False)):
        response = await client.get("/api/v1/overview")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "database_unavailable"
        assert response.headers["x-request-id"]
