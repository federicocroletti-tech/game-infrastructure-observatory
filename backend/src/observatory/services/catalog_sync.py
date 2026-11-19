"""Synchronise adapters' descriptors and the synthetic check catalog into the database."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.adapters.base import PlatformAdapter
from observatory.catalog.schema import Catalog
from observatory.db.models import Component, HealthCheck, Platform
from observatory.domain.enums import ComponentSource

logger = logging.getLogger(__name__)

# Synthetic components are listed after official ones.
SYNTHETIC_POSITION_OFFSET = 1_000_000


@dataclass(frozen=True, slots=True)
class CatalogSyncReport:
    platforms: int
    checks_enabled: int
    checks_disabled: int


def synthetic_component_key(check_id: str) -> str:
    return f"synthetic:{check_id}"


async def sync_platforms(session: AsyncSession, adapters: Mapping[str, PlatformAdapter]) -> None:
    for adapter in adapters.values():
        descriptor = adapter.descriptor
        platform = await session.get(Platform, descriptor.id)
        if platform is None:
            platform = Platform(id=descriptor.id)
            session.add(platform)
        platform.name = descriptor.name
        platform.vendor = descriptor.vendor
        platform.homepage_url = descriptor.homepage_url
        platform.official_status_page_url = descriptor.official_status_page_url
        platform.sort_order = descriptor.sort_order
        platform.source_kind = descriptor.source_kind
        platform.source_name = descriptor.source_name
        platform.source_url = descriptor.source_url
        platform.source_documentation_url = descriptor.source_documentation_url
        platform.limitations = list(descriptor.limitations)
        platform.uncovered_categories = {
            category.value: text for category, text in descriptor.uncovered_categories.items()
        }
    await session.flush()


async def sync_catalog(
    session: AsyncSession, adapters: Mapping[str, PlatformAdapter], catalog: Catalog
) -> CatalogSyncReport:
    await sync_platforms(session, adapters)

    checks = {check.id: check for check in (await session.scalars(select(HealthCheck))).all()}
    components = {
        (component.platform_id, component.key): component
        for component in (
            await session.scalars(
                select(Component).where(Component.source == ComponentSource.SYNTHETIC)
            )
        ).all()
    }

    enabled = 0
    for position, definition in enumerate(catalog.checks):
        if definition.platform not in adapters:
            raise ValueError(f"check {definition.id!r} references unknown platform")
        spec = catalog.resolve(definition)
        key = synthetic_component_key(definition.id)
        component = components.get((definition.platform, key))
        if component is None:
            component = Component(
                platform_id=definition.platform,
                key=key,
                source=ComponentSource.SYNTHETIC,
            )
            session.add(component)
        component.name = definition.name["en"]
        component.name_i18n = definition.name
        component.category = definition.category
        component.description = definition.verifies["en"]
        component.description_i18n = definition.verifies
        component.position = SYNTHETIC_POSITION_OFFSET + position
        component.is_active = definition.enabled
        await session.flush()

        check = checks.pop(definition.id, None)
        if check is None:
            check = HealthCheck(id=definition.id)
            session.add(check)
        check.platform_id = definition.platform
        check.component_id = component.id
        check.name = definition.name["en"]
        check.name_i18n = definition.name
        check.category = definition.category
        check.url = spec.url
        check.method = spec.method
        check.expected_statuses = list(spec.expected_statuses)
        check.follow_redirects = spec.follow_redirects
        check.timeout_seconds = spec.timeout_seconds
        check.interval_seconds = spec.interval_seconds
        check.assertions = spec.assertions.model_dump(exclude_defaults=True, mode="json")
        check.verifies = definition.verifies
        check.limitations = list(definition.limitations)
        check.enabled = definition.enabled
        enabled += int(definition.enabled)

    # Checks removed from the catalog keep their history but stop running.
    for orphan in checks.values():
        orphan.enabled = False
        component = components.get((orphan.platform_id, synthetic_component_key(orphan.id)))
        if component is not None:
            component.is_active = False

    await session.flush()
    report = CatalogSyncReport(
        platforms=len(adapters),
        checks_enabled=enabled,
        checks_disabled=len(catalog.checks) - enabled + len(checks),
    )
    logger.info(
        "catalog_synchronised",
        extra={
            "platforms": report.platforms,
            "checks_enabled": report.checks_enabled,
            "checks_disabled": report.checks_disabled,
        },
    )
    return report
