from __future__ import annotations

import socket
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.registry import build_adapters
from observatory.api.app import create_app
from observatory.api.routes.collect import CollectorDeps
from observatory.catalog.schema import load_catalog
from observatory.config import DEFAULT_CATALOG_PATH, Settings
from observatory.db.models import JobHeartbeat, MetricMeasurement
from tests.factories import make_settings

pytestmark = [pytest.mark.anyio, pytest.mark.db]
TOKEN = "collect-token-for-tests-0123456789"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ON_VERCEL_FRA1 = {"VERCEL": "1", "VERCEL_REGION": "fra1"}


def platform_handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.steampowered.com":
        return httpx.Response(200, json={"servertime": 1795094756})
    return httpx.Response(200, text="<html>ok</html>")


async def fake_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.10", port))]


def collector(environ: dict[str, str]) -> CollectorDeps:
    adapters = build_adapters()
    return CollectorDeps(
        adapters=adapters,
        catalog=load_catalog(DEFAULT_CATALOG_PATH, known_platforms=set(adapters)),
        client_factory=lambda _: httpx.AsyncClient(transport=httpx.MockTransport(platform_handler)),
        resolver=fake_resolver,
        environ=environ,
    )


def collect_settings(database_url: str) -> Settings:
    return make_settings(
        database_url,
        collect_token=TOKEN,
        probe_id="vercel-fra1",
        http_per_host_min_interval_seconds=0,
    )


async def _client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


async def test_cycle_runs_every_check_once_from_the_verified_region(
    migrated_database: str, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    app = create_app(collect_settings(migrated_database), configure_logs=False)
    app.state.collector = collector(ON_VERCEL_FRA1)
    expected = len(load_catalog(DEFAULT_CATALOG_PATH).enabled_specs())
    async for client in _client(app):
        assert (await client.post("/api/v1/internal/collect")).status_code == 401
        response = await client.post("/api/v1/internal/collect", headers=AUTH)
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["probe_id"], body["region_id"], body["runtime_region"]) == (
            "vercel-fra1",
            "europe",
            "fra1",
        )
        assert body["checks"] == body["accepted"] == expected
        assert body["outcomes"] == {"success": expected}

        again = await client.post("/api/v1/internal/collect", headers=AUTH)
        assert (again.status_code, again.json()["error"]["code"]) == (429, "collection_too_soon")

    async with session_factory() as session:
        regions = (await session.scalars(select(MetricMeasurement.region_id).distinct())).all()
        assert list(regions) == ["europe"]
        heartbeat = await session.get(JobHeartbeat, "synthetic:collect")
        assert heartbeat is not None
        assert (heartbeat.run_count, heartbeat.failure_count) == (1, 0)


async def test_region_mismatch_is_refused_and_nothing_is_stored(
    migrated_database: str, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    app = create_app(collect_settings(migrated_database), configure_logs=False)
    app.state.collector = collector({"VERCEL": "1", "VERCEL_REGION": "iad1"})
    async for client in _client(app):
        response = await client.post("/api/v1/internal/collect", headers=AUTH)
        assert (response.status_code, response.json()["error"]["code"]) == (409, "region_mismatch")
    async with session_factory() as session:
        stored = await session.scalar(select(func.count()).select_from(MetricMeasurement))
        assert stored == 0


async def test_collection_is_disabled_without_a_configured_token(migrated_database: str) -> None:
    app = create_app(make_settings(migrated_database), configure_logs=False)
    async for client in _client(app):
        response = await client.post("/api/v1/internal/collect", headers=AUTH)
        assert (response.status_code, response.json()["error"]["code"]) == (
            403,
            "collect_disabled",
        )
