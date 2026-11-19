from __future__ import annotations

from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from observatory.analysis.engine import AnalysisReport, run_analysis
from observatory.api.app import create_app
from observatory.config import Settings
from observatory.db.models import AnalysisResult, Incident
from observatory.domain.enums import CheckOutcome, IncidentImpact, IncidentSource
from observatory.services.retention import apply_retention
from observatory.timeutils import utcnow
from tests.factories import add_samples, make_settings, seed_catalog

pytestmark = [pytest.mark.anyio, pytest.mark.db]
CHECK = "epic-games.login"
FINGERPRINT = f"check_unavailable:{CHECK}"
Out = CheckOutcome


async def seed_outage(session_factory: async_sessionmaker[AsyncSession], base: Any) -> None:
    """Healthy history three hours ago, then three failures in a row just before ``base``."""
    await seed_catalog(session_factory)
    healthy = [(Out.SUCCESS, 120.0, base - timedelta(hours=3, minutes=k)) for k in range(5)]
    failing = [(Out.HTTP_ERROR, None, base - timedelta(minutes=m)) for m in (3, 2, 1)]
    await add_samples(session_factory, CHECK, healthy + failing)


async def test_finding_is_opened_refreshed_promoted_to_an_incident_and_recovered(
    session_factory: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
    migrated_database: str,
) -> None:
    base = utcnow().replace(second=0, microsecond=0)
    settings = make_settings(migrated_database)
    await seed_outage(session_factory, base)

    opened = await run_analysis(session_factory, settings, now=base)
    assert opened == AnalysisReport(
        active=1, opened=1, resolved=0, incidents_opened=0, incidents_closed=0
    )

    refreshed = await run_analysis(session_factory, settings, now=base + timedelta(minutes=1))
    assert (refreshed.opened, refreshed.active, refreshed.resolved) == (0, 1, 0)
    await _assert_served_by_api(engine, migrated_database)

    # Still active after the detection delay: the outage becomes an incident.
    promoted = await run_analysis(session_factory, settings, now=base + timedelta(minutes=4))
    assert promoted.incidents_opened == 1
    async with session_factory() as session:
        row = (
            await session.scalars(
                select(AnalysisResult).where(AnalysisResult.fingerprint == FINGERPRINT)
            )
        ).one()
        incident = await session.get(Incident, row.detected_incident_id)
        assert row.first_detected_at == base
        assert incident is not None
        assert (incident.source, incident.status, incident.is_active) == (
            IncidentSource.SYNTHETIC_DETECTION,
            "detected",
            True,
        )
        assert incident.impact is IncidentImpact.MAJOR

    # No failure remains in the window: the finding and its incident are closed.
    recovered = await run_analysis(session_factory, settings, now=base + timedelta(minutes=60))
    assert (recovered.resolved, recovered.incidents_closed, recovered.active) == (1, 1, 0)
    async with session_factory() as session:
        row = (
            await session.scalars(
                select(AnalysisResult).where(AnalysisResult.fingerprint == FINGERPRINT)
            )
        ).one()
        incident = await session.get(Incident, row.detected_incident_id)
        assert row.resolved_at == base + timedelta(minutes=60)
        assert incident is not None
        assert (incident.status, incident.is_active) == ("recovered", False)
        assert incident.resolved_at == base + timedelta(minutes=60)


async def test_resolved_findings_are_kept_for_the_analysis_retention_period(
    session_factory: async_sessionmaker[AsyncSession], migrated_database: str
) -> None:
    base = utcnow().replace(second=0, microsecond=0)
    settings: Settings = make_settings(migrated_database)
    await seed_outage(session_factory, base)
    await run_analysis(session_factory, settings, now=base)
    await run_analysis(session_factory, settings, now=base + timedelta(minutes=60))
    resolved_at = base + timedelta(minutes=60)

    within = await apply_retention(session_factory, settings, now=resolved_at + timedelta(days=89))
    assert within.deleted["analysis_results"] == 0
    beyond = await apply_retention(session_factory, settings, now=resolved_at + timedelta(days=91))
    assert beyond.deleted["analysis_results"] == 1


async def _assert_served_by_api(engine: AsyncEngine, migrated_database: str) -> None:
    app = create_app(make_settings(migrated_database), engine=engine, configure_logs=False)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        page = (await client.get("/api/v1/analysis")).json()
    assert page["total"] == 1
    finding = page["items"][0]
    assert (finding["rule"], finding["severity"], finding["is_active"]) == (
        "check_unavailable",
        "critical",
        True,
    )
    assert finding["evidence"][0]["kind"] == "observation"
    assert finding["possible_causes"][0]["likelihood"] in {"high", "medium", "low"}
