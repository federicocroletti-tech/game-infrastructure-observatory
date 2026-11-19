from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.adapters.registry import build_adapters
from observatory.catalog.schema import Catalog, load_catalog
from observatory.config import DEFAULT_CATALOG_PATH
from observatory.db.models import Component, HealthCheck, Platform
from observatory.domain.enums import ComponentSource, SourceKind
from observatory.services.catalog_sync import sync_catalog

pytestmark = [pytest.mark.anyio, pytest.mark.db]


async def count(session: AsyncSession, model: type[object], *where: object) -> int:
    return int(await session.scalar(select(func.count()).select_from(model).where(*where)) or 0)


async def test_sync_creates_platforms_checks_and_components(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    adapters = build_adapters()
    catalog = load_catalog(DEFAULT_CATALOG_PATH, known_platforms=set(adapters))
    for _ in range(2):  # idempotent
        async with session_factory() as session, session.begin():
            report = await sync_catalog(session, adapters, catalog)

    assert report.checks_enabled == len(catalog.checks)
    async with session_factory() as session:
        assert await count(session, Platform) == 4
        assert await count(session, HealthCheck) == len(catalog.checks)
        assert await count(
            session, Component, Component.source == ComponentSource.SYNTHETIC
        ) == len(catalog.checks)
        epic = await session.get(Platform, "epic-games")
        assert epic is not None
        assert epic.source_kind is SourceKind.STATUSPAGE_API
        steam = await session.get(Platform, "steam")
        assert steam is not None
        assert "multiplayer" in steam.uncovered_categories
        check = await session.get(HealthCheck, "steam.web-api")
        assert check is not None
        assert check.assertions == {"json_keys": ["servertime"]}
        assert check.component_id is not None


async def test_removed_checks_are_disabled_not_deleted(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    adapters = build_adapters()
    catalog = load_catalog(DEFAULT_CATALOG_PATH)
    async with session_factory() as session, session.begin():
        await sync_catalog(session, adapters, catalog)

    reduced = Catalog(
        defaults=catalog.defaults,
        checks=[check for check in catalog.checks if check.id != "steam.community"],
    )
    async with session_factory() as session, session.begin():
        report = await sync_catalog(session, adapters, reduced)
    assert report.checks_disabled == 1

    async with session_factory() as session:
        check = await session.get(HealthCheck, "steam.community")
        assert check is not None
        assert not check.enabled
        component = await session.get(Component, check.component_id)
        assert component is not None
        assert not component.is_active
