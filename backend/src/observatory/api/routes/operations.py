"""Regions, analysis and health endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse

from observatory.api.deps import PLATFORM_ID, PaginationDep, SessionDep, SettingsDep
from observatory.api.errors import ApiError
from observatory.api.presenters import finding_out, probe_out
from observatory.db.models import AnalysisResult
from observatory.domain.enums import Severity
from observatory.schemas.analysis import AnalysisPageOut, FindingOut
from observatory.schemas.operations import HealthOut, RegionOut
from observatory.services.queries import (
    FindingState,
    health_report,
    last_analysis_run,
    list_findings,
    list_regions_with_probes,
    probe_activity,
)
from observatory.timeutils import utcnow

regions_router = APIRouter(prefix="/regions", tags=["regions"])
analysis_router = APIRouter(prefix="/analysis", tags=["analysis"])
health_router = APIRouter(prefix="/health", tags=["health"])


@regions_router.get("", response_model=list[RegionOut], summary="Monitoring regions and probes")
async def list_regions(session: SessionDep, settings: SettingsDep) -> list[RegionOut]:
    now = utcnow()
    regions = []
    for region, probes in await list_regions_with_probes(session):
        items = [
            probe_out(probe, probe_activity(probe, now, settings.synthetic_stale_after_seconds))
            for probe in probes
        ]
        active = sum(1 for item in items if item.activity == "active")
        regions.append(
            RegionOut(
                id=region.id,
                name=region.name,
                active_probes=active,
                coverage="active" if active else "no_active_probe",
                probes=items,
            )
        )
    return regions


@analysis_router.get("", response_model=AnalysisPageOut, summary="Correlation engine findings")
async def get_analysis(
    session: SessionDep,
    page: PaginationDep,
    state: Annotated[FindingState, Query()] = "active",
    platform_id: Annotated[str | None, Query(pattern=PLATFORM_ID)] = None,
    severity: Annotated[Severity | None, Query()] = None,
) -> AnalysisPageOut:
    findings, total = await list_findings(
        session,
        state=state,
        platform_id=platform_id,
        severity=severity,
        limit=page.limit,
        offset=page.offset,
    )
    return AnalysisPageOut(
        items=[finding_out(finding) for finding in findings],
        total=total,
        limit=page.limit,
        offset=page.offset,
        last_run_at=await last_analysis_run(session),
    )


@analysis_router.get("/{finding_id}", response_model=FindingOut, summary="Single finding")
async def get_finding(finding_id: Annotated[int, Path(ge=1)], session: SessionDep) -> FindingOut:
    finding = await session.get(AnalysisResult, finding_id)
    if finding is None:
        raise ApiError(404, "finding_not_found", f"unknown finding {finding_id}")
    return finding_out(finding)


@health_router.get(
    "",
    response_model=HealthOut,
    summary="Service health (database and worker jobs)",
    responses={503: {"description": "Database unreachable"}},
)
async def health(session: SessionDep) -> HealthOut:
    return await health_report(session, utcnow())


@health_router.get("/live", summary="Liveness probe (no dependencies)")
async def live() -> JSONResponse:
    return JSONResponse({"status": "ok"})
