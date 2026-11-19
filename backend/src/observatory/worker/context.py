"""Dependencies shared by worker jobs."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from observatory.adapters.base import PlatformAdapter
from observatory.adapters.registry import build_adapters
from observatory.catalog.schema import Catalog, load_catalog
from observatory.config import Settings
from observatory.db.session import create_engine, create_session_factory
from observatory.http.client import (
    HostRateLimiter,
    ResilientHttpClient,
    RetryPolicy,
    create_async_client,
)


@dataclass(slots=True)
class WorkerContext:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    adapters: dict[str, PlatformAdapter]
    catalog: Catalog
    limiter: HostRateLimiter
    official_http: ResilientHttpClient
    synthetic_client: httpx.AsyncClient


@asynccontextmanager
async def worker_context(settings: Settings) -> AsyncIterator[WorkerContext]:
    adapters = build_adapters()
    catalog = load_catalog(settings.catalog_path, known_platforms=set(adapters))
    engine = create_engine(settings, application_name="observatory-worker")
    limiter = HostRateLimiter(settings.http_per_host_min_interval_seconds)
    official_client = create_async_client(settings, keepalive=True)
    synthetic_client = create_async_client(settings, keepalive=False)
    try:
        yield WorkerContext(
            settings=settings,
            engine=engine,
            session_factory=create_session_factory(engine),
            adapters=adapters,
            catalog=catalog,
            limiter=limiter,
            official_http=ResilientHttpClient(
                official_client,
                retry=RetryPolicy(
                    max_retries=settings.http_max_retries,
                    backoff_base_seconds=settings.http_backoff_base_seconds,
                    backoff_max_seconds=settings.http_backoff_max_seconds,
                ),
                limiter=limiter,
            ),
            synthetic_client=synthetic_client,
        )
    finally:
        await official_client.aclose()
        await synthetic_client.aclose()
        await engine.dispose()
