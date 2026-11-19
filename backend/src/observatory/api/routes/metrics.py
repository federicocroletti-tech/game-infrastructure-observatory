from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from observatory.api.deps import PLATFORM_ID, SessionDep, SettingsDep, TimeRangeDep
from observatory.api.errors import ApiError
from observatory.domain.enums import ComponentCategory
from observatory.schemas.metrics import (
    AvailabilityResponse,
    ErrorsResponse,
    GroupBy,
    LatencyResponse,
)
from observatory.services.metrics_query import MetricsQuery, MetricsRangeError, MetricsService
from observatory.timeutils import utcnow

router = APIRouter(prefix="/metrics", tags=["metrics"])


def metrics_query(
    window: TimeRangeDep,
    group_by: Annotated[GroupBy, Query(description="Series dimension")] = "platform",
    bucket_seconds: Annotated[
        int | None, Query(ge=60, le=86_400, description="Bucket size; automatic when omitted")
    ] = None,
    platform_id: Annotated[str | None, Query(pattern=PLATFORM_ID)] = None,
    check_id: Annotated[str | None, Query(max_length=96)] = None,
    category: Annotated[ComponentCategory | None, Query()] = None,
    region_id: Annotated[str | None, Query(max_length=32)] = None,
    probe_id: Annotated[str | None, Query(max_length=64)] = None,
) -> MetricsQuery:
    return MetricsQuery(
        start=window.start,
        end=window.end,
        group_by=group_by,
        bucket_seconds=bucket_seconds,
        platform_id=platform_id,
        check_id=check_id,
        category=category,
        region_id=region_id,
        probe_id=probe_id,
    )


QueryDep = Annotated[MetricsQuery, Depends(metrics_query)]


def _service(session: SessionDep, settings: SettingsDep) -> MetricsService:
    return MetricsService(session, raw_retention_days=settings.raw_retention_days, now=utcnow())


ServiceDep = Annotated[MetricsService, Depends(_service)]


def _range_error(exc: MetricsRangeError) -> ApiError:
    return ApiError(422, "invalid_metrics_range", str(exc))


@router.get("/latency", response_model=LatencyResponse, summary="Response time series")
async def latency(query: QueryDep, service: ServiceDep) -> LatencyResponse:
    try:
        return await service.latency(query)
    except MetricsRangeError as exc:
        raise _range_error(exc) from exc


@router.get(
    "/availability", response_model=AvailabilityResponse, summary="Availability percentage series"
)
async def availability(query: QueryDep, service: ServiceDep) -> AvailabilityResponse:
    try:
        return await service.availability(query)
    except MetricsRangeError as exc:
        raise _range_error(exc) from exc


@router.get("/errors", response_model=ErrorsResponse, summary="Failures by outcome over time")
async def errors(query: QueryDep, service: ServiceDep) -> ErrorsResponse:
    try:
        return await service.errors(query)
    except MetricsRangeError as exc:
        raise _range_error(exc) from exc
