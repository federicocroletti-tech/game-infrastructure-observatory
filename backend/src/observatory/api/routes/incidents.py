from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query
from pydantic import AwareDatetime
from sqlalchemy import select

from observatory.api.deps import PLATFORM_ID, PaginationDep, SessionDep
from observatory.api.errors import ApiError
from observatory.api.presenters import incident_detail_out, incident_out
from observatory.db.models import Platform
from observatory.domain.enums import IncidentKind, IncidentSource
from observatory.schemas.common import Page
from observatory.schemas.incidents import IncidentDetailOut, IncidentOut
from observatory.services.queries import IncidentState, get_incident, list_incidents
from observatory.timeutils import utcnow

router = APIRouter(prefix="/incidents", tags=["incidents"])


async def _platforms(session: SessionDep) -> dict[str, Platform]:
    return {p.id: p for p in await session.scalars(select(Platform))}


@router.get("", response_model=Page[IncidentOut], summary="Official and detected incidents")
async def get_incidents(
    session: SessionDep,
    page: PaginationDep,
    state: Annotated[IncidentState, Query(description="Lifecycle filter")] = "all",
    platform_id: Annotated[str | None, Query(pattern=PLATFORM_ID)] = None,
    source: Annotated[IncidentSource | None, Query()] = None,
    kind: Annotated[IncidentKind | None, Query()] = None,
    start: Annotated[
        AwareDatetime | None, Query(alias="from", description="Overlapping window start")
    ] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to", description="Window end")] = None,
) -> Page[IncidentOut]:
    if start is not None and end is not None and start >= end:
        raise ApiError(422, "invalid_time_range", "'from' must be earlier than 'to'")
    incidents, total = await list_incidents(
        session,
        state=state,
        platform_id=platform_id,
        source=source,
        kind=kind,
        start=start,
        end=end,
        limit=page.limit,
        offset=page.offset,
    )
    platforms = await _platforms(session)
    now = utcnow()
    return Page[IncidentOut](
        items=[incident_out(incident, platforms, now) for incident in incidents],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{incident_id}", response_model=IncidentDetailOut, summary="Incident with updates")
async def get_incident_detail(
    incident_id: Annotated[int, Path(ge=1)], session: SessionDep
) -> IncidentDetailOut:
    incident = await get_incident(session, incident_id)
    if incident is None:
        raise ApiError(404, "incident_not_found", f"unknown incident {incident_id}")
    return incident_detail_out(incident, await _platforms(session), utcnow())
