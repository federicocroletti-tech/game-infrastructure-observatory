"""Endpoints for remote probes (bearer probe token) and administration (bearer admin token)."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Path
from sqlalchemy import select

from observatory.api.deps import AdminDep, ProbeDep, SessionDep, SettingsDep
from observatory.api.errors import ApiError
from observatory.api.presenters import probe_out
from observatory.catalog.schema import CheckAssertions, CheckSpec
from observatory.db.models import HealthCheck, Probe
from observatory.schemas.operations import (
    MeasurementBatchIn,
    MeasurementBatchOut,
    ProbeChecksOut,
    ProbeCreateIn,
    ProbeOut,
    ProbeSelfOut,
    ProbeTokenOut,
    ProbeUpdateIn,
    RejectedMeasurement,
)
from observatory.services.measurements import store_results
from observatory.services.probes import (
    ProbeConfigurationError,
    ProbeConflictError,
    ProbeIdentity,
    register_remote_probe,
    rotate_probe_token,
)
from observatory.services.queries import probe_activity
from observatory.timeutils import utcnow

probes_router = APIRouter(prefix="/probes", tags=["probes"])
admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[AdminDep])
ProbeIdPath = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")]


@probes_router.get("/me", response_model=ProbeSelfOut, summary="Identity of the calling probe")
async def whoami(probe: ProbeDep) -> ProbeSelfOut:
    return ProbeSelfOut(id=probe.id, name=probe.name, region_id=probe.region_id)


@probes_router.get("/checks", response_model=ProbeChecksOut, summary="Checks a probe must run")
async def probe_checks(probe: ProbeDep, session: SessionDep) -> ProbeChecksOut:
    checks = await session.scalars(
        select(HealthCheck).where(HealthCheck.enabled.is_(True)).order_by(HealthCheck.id)
    )
    return ProbeChecksOut(
        items=[
            CheckSpec(
                id=check.id,
                platform_id=check.platform_id,
                category=check.category,
                url=check.url,
                method="HEAD" if check.method == "HEAD" else "GET",
                expected_statuses=tuple(check.expected_statuses),
                follow_redirects=check.follow_redirects,
                timeout_seconds=check.timeout_seconds,
                interval_seconds=check.interval_seconds,
                assertions=CheckAssertions.model_validate(check.assertions),
            )
            for check in checks
        ]
    )


@probes_router.post(
    "/measurements",
    response_model=MeasurementBatchOut,
    summary="Submit measurements (region is taken from the probe registration)",
)
async def submit_measurements(
    batch: MeasurementBatchIn, probe: ProbeDep, session: SessionDep, settings: SettingsDep
) -> MeasurementBatchOut:
    now = utcnow()
    report = await store_results(
        session,
        ProbeIdentity(probe.id, probe.region_id),
        batch.measurements,
        oldest_accepted=now - timedelta(days=settings.raw_retention_days),
        now=now,
    )
    await session.commit()
    return MeasurementBatchOut(
        accepted=report.accepted,
        rejected=[RejectedMeasurement(index=i, reason=r) for i, r in report.rejected],
    )


@admin_router.get("/probes", response_model=list[ProbeOut], summary="List probes")
async def admin_list_probes(session: SessionDep, settings: SettingsDep) -> list[ProbeOut]:
    now = utcnow()
    probes = await session.scalars(select(Probe).order_by(Probe.id))
    return [
        probe_out(p, probe_activity(p, now, settings.synthetic_stale_after_seconds)) for p in probes
    ]


@admin_router.post(
    "/probes", response_model=ProbeTokenOut, status_code=201, summary="Register a remote probe"
)
async def admin_create_probe(body: ProbeCreateIn, session: SessionDep) -> ProbeTokenOut:
    try:
        probe, token = await register_remote_probe(
            session, probe_id=body.id, region_id=body.region_id, name=body.name
        )
    except ProbeConflictError as exc:
        raise ApiError(409, "probe_exists", str(exc)) from exc
    except ProbeConfigurationError as exc:
        raise ApiError(422, "unknown_region", str(exc)) from exc
    await session.commit()
    return ProbeTokenOut(probe=probe_out(probe, "never_seen"), token=token)


async def _remote_probe(session: SessionDep, probe_id: str) -> Probe:
    probe = await session.get(Probe, probe_id)
    if probe is None:
        raise ApiError(404, "probe_not_found", f"unknown probe {probe_id!r}")
    return probe


@admin_router.post(
    "/probes/{probe_id}/rotate-token", response_model=ProbeTokenOut, summary="Rotate a probe token"
)
async def admin_rotate_token(
    probe_id: ProbeIdPath, session: SessionDep, settings: SettingsDep
) -> ProbeTokenOut:
    probe = await _remote_probe(session, probe_id)
    try:
        token = await rotate_probe_token(session, probe)
    except ProbeConflictError as exc:
        raise ApiError(409, "not_a_remote_probe", str(exc)) from exc
    await session.commit()
    activity = probe_activity(probe, utcnow(), settings.synthetic_stale_after_seconds)
    return ProbeTokenOut(probe=probe_out(probe, activity), token=token)


@admin_router.patch("/probes/{probe_id}", response_model=ProbeOut, summary="Enable or disable")
async def admin_update_probe(
    probe_id: ProbeIdPath, body: ProbeUpdateIn, session: SessionDep, settings: SettingsDep
) -> ProbeOut:
    probe = await _remote_probe(session, probe_id)
    probe.enabled = body.enabled
    await session.commit()
    return probe_out(probe, probe_activity(probe, utcnow(), settings.synthetic_stale_after_seconds))
