from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query

from observatory.api.deps import PLATFORM_ID, PaginationDep, SessionDep, SettingsDep
from observatory.api.errors import ApiError
from observatory.api.presenters import (
    component_out,
    merge_counts,
    platform_detail_out,
    platform_out,
)
from observatory.domain.enums import ComponentCategory, ComponentSource, HealthStatus
from observatory.schemas.common import Page
from observatory.schemas.status import ComponentOut, OverviewOut, PlatformDetailOut, PlatformOut
from observatory.services.queries import count_active_findings
from observatory.services.status_view import PlatformState, StatusViewService
from observatory.timeutils import utcnow

router = APIRouter(tags=["platforms"])
PlatformIdPath = Annotated[str, Path(pattern=PLATFORM_ID)]


async def _single_platform(
    session: SessionDep, settings: SettingsDep, platform_id: str
) -> PlatformState:
    states = await StatusViewService(session, settings, utcnow()).platform_states(platform_id)
    if not states:
        raise ApiError(404, "platform_not_found", f"unknown platform {platform_id!r}")
    return states[0]


@router.get("/overview", response_model=OverviewOut, summary="Dashboard overview")
async def get_overview(session: SessionDep, settings: SettingsDep) -> OverviewOut:
    now = utcnow()
    states = await StatusViewService(session, settings, now).platform_states()
    platforms = [platform_out(state, now) for state in states]
    updates = [p.last_updated_at for p in platforms if p.last_updated_at]
    return OverviewOut(
        generated_at=now,
        platforms_monitored=len(platforms),
        services=merge_counts(p.component_counts for p in platforms),
        active_incidents=sum(p.active_incidents for p in platforms),
        upcoming_maintenances=sum(p.upcoming_maintenances for p in platforms),
        active_findings=await count_active_findings(session),
        last_updated_at=max(updates, default=None),
        platforms=platforms,
    )


@router.get("/platforms", response_model=list[PlatformOut], summary="Monitored platforms")
async def list_platforms(session: SessionDep, settings: SettingsDep) -> list[PlatformOut]:
    now = utcnow()
    states = await StatusViewService(session, settings, now).platform_states()
    return [platform_out(state, now) for state in states]


@router.get("/platforms/{platform_id}", response_model=PlatformDetailOut, summary="Platform detail")
async def get_platform(
    platform_id: PlatformIdPath, session: SessionDep, settings: SettingsDep
) -> PlatformDetailOut:
    return platform_detail_out(await _single_platform(session, settings, platform_id), utcnow())


@router.get(
    "/platforms/{platform_id}/components",
    response_model=Page[ComponentOut],
    summary="Official and synthetic components of a platform",
)
async def list_components(
    platform_id: PlatformIdPath,
    session: SessionDep,
    settings: SettingsDep,
    page: PaginationDep,
    category: Annotated[ComponentCategory | None, Query()] = None,
    source: Annotated[ComponentSource | None, Query()] = None,
    status: Annotated[HealthStatus | None, Query()] = None,
) -> Page[ComponentOut]:
    state = await _single_platform(session, settings, platform_id)
    components = [
        c
        for c in state.components
        if (category is None or c.component.category is category)
        and (source is None or c.component.source is source)
        and (status is None or c.reading.status is status)
    ]
    now = utcnow()
    window = components[page.offset : page.offset + page.limit]
    return Page[ComponentOut](
        items=[component_out(c, now) for c in window],
        total=len(components),
        limit=page.limit,
        offset=page.offset,
    )
