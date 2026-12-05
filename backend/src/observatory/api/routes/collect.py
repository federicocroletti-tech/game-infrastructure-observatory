"""Serverless collection trigger (bearer ``COLLECT_TOKEN``), called by an external scheduler."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request

from observatory.adapters.base import PlatformAdapter
from observatory.adapters.registry import build_adapters
from observatory.api.deps import SettingsDep, require_collect_token, session_factory_of
from observatory.api.errors import ApiError
from observatory.catalog.schema import Catalog, load_catalog
from observatory.config import Settings
from observatory.http.client import create_async_client
from observatory.monitoring.runner import Resolver, system_resolver
from observatory.schemas.operations import CollectOut
from observatory.services.collection import CollectionError, run_collection_cycle
from observatory.services.probes import ProbeConfigurationError

router = APIRouter(
    prefix="/internal", tags=["internal"], dependencies=[Depends(require_collect_token)]
)


def _synthetic_client(settings: Settings) -> httpx.AsyncClient:
    return create_async_client(settings, keepalive=False)


@dataclass(slots=True)
class CollectorDeps:
    adapters: dict[str, PlatformAdapter]
    catalog: Catalog
    client_factory: Callable[[Settings], httpx.AsyncClient] = _synthetic_client
    resolver: Resolver = system_resolver
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)


def default_collector(settings: Settings) -> CollectorDeps:
    adapters = build_adapters()
    catalog = load_catalog(settings.catalog_path, known_platforms=set(adapters))
    return CollectorDeps(adapters=adapters, catalog=catalog)


def _collector(request: Request) -> CollectorDeps:
    deps: CollectorDeps | None = getattr(request.app.state, "collector", None)
    if deps is None:
        deps = request.app.state.collector = default_collector(request.app.state.settings)
    return deps


@router.post(
    "/collect",
    response_model=CollectOut,
    summary="Run one synthetic collection cycle from this deployment's region",
)
async def collect(
    request: Request,
    settings: SettingsDep,
    collector: Annotated[CollectorDeps, Depends(_collector)],
) -> CollectOut:
    async with collector.client_factory(settings) as client:
        try:
            report = await run_collection_cycle(
                session_factory_of(request.app),
                settings,
                collector.adapters,
                collector.catalog,
                client=client,
                environ=collector.environ,
                resolver=collector.resolver,
            )
        except CollectionError as exc:
            raise ApiError(exc.status_code, exc.code, exc.message) from exc
        except ProbeConfigurationError as exc:
            raise ApiError(409, "probe_misconfigured", str(exc)) from exc
    return CollectOut(**asdict(report))
