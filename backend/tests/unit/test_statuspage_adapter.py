from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from observatory.adapters.base import SourceFormatError, classify_component
from observatory.adapters.epic_games import EPIC_CATEGORY_RULES, EpicGamesAdapter
from observatory.adapters.registry import build_adapters
from observatory.adapters.statuspage import parse_statuspage
from observatory.domain.enums import ComponentCategory, HealthStatus, IncidentImpact, IncidentKind
from observatory.http.client import FetchError
from tests.helpers import load_fixture, make_http, statuspage_handler

NOW = datetime(2026, 11, 18, 22, 40, tzinfo=UTC)
C = ComponentCategory


def parse(**overrides: object) -> object:
    arguments: dict[str, object] = {
        "base_url": "https://status.epicgames.com",
        "summary": load_fixture("statuspage_summary.json"),
        "incidents": load_fixture("statuspage_incidents.json"),
        "maintenances": load_fixture("statuspage_maintenances.json"),
        "rules": EPIC_CATEGORY_RULES,
        "fetched_at": NOW,
        "http_status": 200,
        "attempts": 1,
        "duration_ms": 12.0,
    }
    arguments.update(overrides)
    return parse_statuspage(**arguments)  # type: ignore[arg-type]


class TestParseStatuspage:
    def test_page_status_and_components(self) -> None:
        snapshot = parse()
        assert snapshot.status is HealthStatus.DEGRADED
        assert snapshot.status_raw == "minor"
        assert snapshot.source_updated_at == datetime(2026, 11, 18, 22, 39, 19, 928000, UTC)
        by_id = {component.external_id: component for component in snapshot.components}
        # Groups are roll-ups and are not stored as components.
        assert set(by_id) == {"c-fn-login", "c-fn-mm", "c-eos-lobbies", "c-eos-lb", "c-fab"}
        assert by_id["c-fn-mm"].group_name == "Fortnite"
        assert by_id["c-fn-mm"].status is HealthStatus.DEGRADED
        assert by_id["c-eos-lobbies"].status is HealthStatus.PARTIAL_OUTAGE
        assert by_id["c-fab"].group_name is None

    def test_components_are_categorised(self) -> None:
        categories = {c.external_id: c.category for c in parse().components}
        assert categories == {
            "c-fn-login": C.LOGIN,
            "c-fn-mm": C.MULTIPLAYER,
            "c-eos-lobbies": C.MULTIPLAYER,
            "c-eos-lb": C.API,
            "c-fab": C.STORE,
        }

    def test_incidents_and_maintenances_are_merged(self) -> None:
        snapshot = parse()
        incidents = {incident.external_id: incident for incident in snapshot.incidents}
        assert set(incidents) == {"inc-active", "inc-resolved", "mnt-upcoming", "mnt-done"}
        active = incidents["inc-active"]
        # The summary copy is newer than the history copy and wins.
        assert len(active.updates) == 2
        assert active.is_active
        assert active.impact is IncidentImpact.MINOR
        assert active.component_external_ids == ("c-fn-mm",)
        assert active.started_at == datetime(2026, 11, 18, 22, 5, tzinfo=UTC)
        resolved = incidents["inc-resolved"]
        assert not resolved.is_active
        assert resolved.resolved_at == datetime(2026, 11, 10, 9, 45, tzinfo=UTC)
        assert resolved.url == "https://status.epicgames.com/incidents/inc-resolved"
        upcoming = incidents["mnt-upcoming"]
        assert upcoming.kind is IncidentKind.MAINTENANCE
        assert not upcoming.is_active
        assert upcoming.scheduled_for == datetime(2026, 11, 25, 8, tzinfo=UTC)
        assert snapshot.history_complete

    def test_history_is_marked_incomplete_without_history_endpoints(self) -> None:
        snapshot = parse(incidents=None, maintenances=None)
        assert not snapshot.history_complete
        assert {i.external_id for i in snapshot.incidents} == {"inc-active", "mnt-upcoming"}
        assert not parse(incidents=None).history_complete

    def test_unexpected_payload_raises_source_format_error(self) -> None:
        with pytest.raises(SourceFormatError, match=r"summary\.json"):
            parse(summary={"page": {}, "status": "up"})

    def test_naive_timestamps_are_rejected(self) -> None:
        summary = load_fixture("statuspage_summary.json")
        summary["page"]["updated_at"] = "2026-11-18T22:39:19"
        with pytest.raises(SourceFormatError):
            parse(summary=summary)


@pytest.mark.parametrize(
    ("name", "group", "expected"),
    [
        ("Login", "Fortnite", C.LOGIN),
        ("Epic Account Services - Authentication", "Epic Online Services", C.LOGIN),
        ("Game Services - Authentication", "Epic Online Services", C.LOGIN),
        ("Matchmaking", "Rocket League", C.MULTIPLAYER),
        ("Game Services", "Fortnite", C.MULTIPLAYER),
        ("Peer-to-Peer (P2P)", "Epic Online Services", C.MULTIPLAYER),
        ("Playing", "UEFN", C.MULTIPLAYER),
        ("Parties, Friends, and Messaging", "Fall Guys", C.SOCIAL),
        ("Voice Chat", "Fortnite", C.SOCIAL),
        ("Download/Installation", "Epic Games Store", C.DOWNLOADS),
        ("Purchasing/Refunding", "Epic Games Store", C.PAYMENTS),
        ("Epic Games Store Ecommerce", "Epic Online Services", C.PAYMENTS),
        ("Item Shop", "Fortnite", C.STORE),
        ("Website", "Rocket League", C.WEB),
        ("Developer Portal", "Epic Online Services", C.WEB),
        ("Leaderboards", "Epic Online Services", C.API),
        ("MetaHuman Creator", None, C.OTHER),
    ],
)
def test_epic_category_rules(name: str, group: str | None, expected: ComponentCategory) -> None:
    assert classify_component(EPIC_CATEGORY_RULES, name, group) is expected


@pytest.mark.anyio
async def test_fetch_official_reads_the_three_endpoints() -> None:
    requested: list[str] = []
    serve = statuspage_handler()

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        return serve(request)

    http, _, client = make_http(handler)
    async with client:
        snapshot = await EpicGamesAdapter().fetch_official(http, now=NOW, request_timeout=5)
    assert requested == [
        "/api/v2/summary.json",
        "/api/v2/incidents.json",
        "/api/v2/scheduled-maintenances.json",
    ]
    assert snapshot.attempts == 3
    assert snapshot.partial_errors == ()


@pytest.mark.anyio
async def test_history_failure_degrades_gracefully() -> None:
    http, sleep, client = make_http(
        statuspage_handler({"incidents.json": httpx.Response(503)}), max_retries=1
    )
    async with client:
        snapshot = await EpicGamesAdapter().fetch_official(http, now=NOW, request_timeout=5)
    assert snapshot.partial_errors == ("incidents.json: HTTP 503",)
    assert not snapshot.history_complete
    assert len(sleep.calls) == 1  # one retry, with backoff, before giving up


@pytest.mark.anyio
async def test_summary_failure_raises() -> None:
    http, _, client = make_http(statuspage_handler({"summary.json": httpx.Response(404)}))
    async with client:
        with pytest.raises(FetchError) as error:
            await EpicGamesAdapter().fetch_official(http, now=NOW, request_timeout=5)
    assert error.value.status_code == 404
    assert error.value.attempts == 1


@pytest.mark.anyio
async def test_synthetic_only_adapters_have_no_official_source() -> None:
    adapters = build_adapters()
    assert {pid for pid, adapter in adapters.items() if adapter.has_official_source} == {
        "epic-games"
    }
    http, _, client = make_http(statuspage_handler())
    async with client:
        with pytest.raises(NotImplementedError):
            await adapters["steam"].fetch_official(http, now=NOW, request_timeout=5)


def test_synthetic_only_adapters_declare_their_gaps() -> None:
    for platform_id, adapter in build_adapters().items():
        descriptor = adapter.descriptor
        assert descriptor.limitations, platform_id
        if not adapter.has_official_source:
            assert C.MULTIPLAYER in descriptor.uncovered_categories, platform_id
