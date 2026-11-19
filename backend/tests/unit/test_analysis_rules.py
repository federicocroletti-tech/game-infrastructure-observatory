from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from observatory.analysis.context import (
    AnalysisContext,
    CheckRef,
    OfficialIncidentRef,
    PlatformRef,
    ProbeRef,
    SeriesStats,
    Tally,
)
from observatory.analysis.narrative import render
from observatory.analysis.rules import Finding, Thresholds, evaluate
from observatory.domain.enums import (
    CheckOutcome,
    ComponentCategory,
    ConfidenceLevel,
    HealthStatus,
    IncidentImpact,
    Severity,
)
from observatory.domain.i18n import lt, untranslated
from observatory.domain.status import SampleView

Out = CheckOutcome
Cat = ComponentCategory
NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)
THRESHOLDS = Thresholds(
    min_samples=3,
    error_rate=0.2,
    latency_factor=2.0,
    degraded_latency_ms=3000.0,
    official_stale_after=timedelta(minutes=10),
)
EU = ProbeRef("local-1", "Local probe", "europe")
NA = ProbeRef("remote-na", "Remote probe", "north-america")
REGIONS = {"europe": lt("Europa", "Europa"), "north-america": lt("Nord America", "Nord America")}


def check(check_id: str, platform_id: str, category: ComponentCategory) -> CheckRef:
    return CheckRef(
        id=check_id, platform_id=platform_id, category=category, name=untranslated(check_id)
    )


def platform(platform_id: str, **overrides: Any) -> PlatformRef:
    values: dict[str, Any] = {
        "id": platform_id,
        "name": platform_id.upper(),
        "has_official_source": False,
        "official_status": None,
        "last_poll_at": None,
        "last_success_at": None,
        "last_error": None,
    }
    return PlatformRef(**{**values, **overrides})


def series(
    check_id: str,
    probe: ProbeRef,
    *,
    window: dict[CheckOutcome, int],
    baseline: dict[CheckOutcome, int] | None = None,
    recent: Sequence[CheckOutcome] = (),
    window_ms: float | None = None,
    baseline_ms: float | None = None,
) -> SeriesStats:
    return SeriesStats(
        check_id=check_id,
        probe_id=probe.id,
        window=Tally(window),
        baseline=Tally(baseline or {Out.SUCCESS: 50}),
        window_median_ms=window_ms,
        baseline_median_ms=baseline_ms,
        recent=tuple(SampleView(outcome=outcome, total_ms=None) for outcome in recent),
    )


def build(
    checks: Sequence[CheckRef],
    platforms: Sequence[PlatformRef],
    all_series: Sequence[SeriesStats],
    *,
    probes: Sequence[ProbeRef] = (EU,),
    components_down: dict[str, frozenset[ComponentCategory]] | None = None,
    incidents: dict[str, tuple[OfficialIncidentRef, ...]] | None = None,
) -> AnalysisContext:
    return AnalysisContext(
        now=NOW,
        window_start=NOW - timedelta(minutes=15),
        checks={c.id: c for c in checks},
        probes={p.id: p for p in probes},
        regions=REGIONS,
        platforms={p.id: p for p in platforms},
        series=tuple(all_series),
        official_components_down=components_down or {},
        official_incidents=incidents or {},
    )


def findings_of(context: AnalysisContext) -> dict[str, Finding]:
    return {f.fingerprint: f for f in evaluate(context, THRESHOLDS)}


def test_three_failures_in_a_row_make_a_check_unavailable_not_a_rate_spike() -> None:
    login = check("epic.login", "epic", Cat.LOGIN)
    context = build(
        [login],
        [platform("epic")],
        [
            series(
                "epic.login",
                EU,
                window={Out.HTTP_ERROR: 4, Out.SUCCESS: 2},
                recent=(Out.HTTP_ERROR, Out.HTTP_ERROR, Out.HTTP_ERROR, Out.SUCCESS, Out.SUCCESS),
            )
        ],
    )
    findings = findings_of(context)
    assert set(findings) == {"check_unavailable:epic.login"}
    assert findings["check_unavailable:epic.login"].severity is Severity.CRITICAL


def test_error_rate_is_reported_only_when_it_rises_above_the_baseline() -> None:
    mixed = (Out.HTTP_ERROR, Out.SUCCESS, Out.HTTP_ERROR, Out.SUCCESS)
    context = build(
        [check("a.web", "a", Cat.WEB), check("b.web", "b", Cat.WEB)],
        [platform("a"), platform("b")],
        [
            series(
                "a.web",
                EU,
                window={Out.SUCCESS: 7, Out.HTTP_ERROR: 3},
                baseline={Out.SUCCESS: 49, Out.HTTP_ERROR: 1},
                recent=mixed,
            ),
            series(
                "b.web",
                EU,
                window={Out.SUCCESS: 6, Out.HTTP_ERROR: 4},
                baseline={Out.SUCCESS: 6, Out.HTTP_ERROR: 4},
                recent=mixed,
            ),
        ],
    )
    fingerprints = set(findings_of(context))
    assert "error_rate_increase:a.web" in fingerprints
    assert "error_rate_increase:b.web" not in fingerprints


def test_latency_regression_needs_both_a_relative_and_an_absolute_change() -> None:
    healthy = (Out.SUCCESS, Out.SUCCESS, Out.SUCCESS)
    context = build(
        [check("a.store", "a", Cat.STORE), check("b.store", "b", Cat.STORE)],
        [platform("a"), platform("b")],
        [
            series(
                "a.store",
                EU,
                window={Out.SUCCESS: 10},
                baseline={Out.SUCCESS: 10},
                recent=healthy,
                window_ms=900,
                baseline_ms=300,
            ),
            series(
                "b.store",
                EU,
                window={Out.SUCCESS: 10},
                baseline={Out.SUCCESS: 10},
                recent=healthy,
                window_ms=150,
                baseline_ms=50,
            ),
        ],
    )
    assert set(findings_of(context)) == {"latency_regression:a.store"}


def test_a_probe_failing_everywhere_with_network_errors_is_local() -> None:
    context = build(
        [check("a.web", "a", Cat.WEB), check("b.web", "b", Cat.WEB)],
        [platform("a"), platform("b")],
        [
            series(
                "a.web",
                EU,
                window={Out.TIMEOUT: 5, Out.SUCCESS: 1},
                recent=(Out.TIMEOUT, Out.TIMEOUT, Out.TIMEOUT),
            ),
            series(
                "b.web",
                EU,
                window={Out.DNS_ERROR: 4, Out.SUCCESS: 1},
                recent=(Out.DNS_ERROR, Out.DNS_ERROR, Out.DNS_ERROR),
            ),
        ],
    )
    # The platforms look down from this probe only: no platform finding may be raised.
    assert set(findings_of(context)) == {"probe_connectivity:local-1"}


def test_untrusted_certificates_on_several_targets_are_inspection_not_outages() -> None:
    untrusted = (Out.UNTRUSTED_CERTIFICATE,) * 3
    context = build(
        [check("steam.store", "steam", Cat.STORE), check("xbox.login", "xbox", Cat.LOGIN)],
        [platform("steam"), platform("xbox")],
        [
            series("steam.store", EU, window={Out.UNTRUSTED_CERTIFICATE: 6}, recent=untrusted),
            series("xbox.login", EU, window={Out.UNTRUSTED_CERTIFICATE: 6}, recent=untrusted),
        ],
    )
    findings = findings_of(context)
    assert set(findings) == {"tls_inspection:local-1"}
    assert findings["tls_inspection:local-1"].severity is Severity.INFO


def test_a_failing_category_is_circumscribed_and_the_healthy_ones_are_named() -> None:
    context = build(
        [check("epic.login", "epic", Cat.LOGIN), check("epic.web", "epic", Cat.WEB)],
        [platform("epic")],
        [
            series(
                "epic.login",
                EU,
                window={Out.HTTP_ERROR: 3, Out.SUCCESS: 1},
                recent=(Out.HTTP_ERROR,) * 3,
            ),
            series("epic.web", EU, window={Out.SUCCESS: 10}, recent=(Out.SUCCESS,) * 3),
        ],
    )
    summary = findings_of(context)["check_unavailable:epic.login"].summary
    assert "limited to Login. Checks for Website keep responding." in summary["en"]
    assert "circoscritto a Accesso. I controlli di Sito web continuano" in summary["it"]


def test_several_failing_categories_of_one_platform_are_summarised_together() -> None:
    context = build(
        [
            check("epic.login", "epic", Cat.LOGIN),
            check("epic.multiplayer", "epic", Cat.MULTIPLAYER),
            check("epic.web", "epic", Cat.WEB),
        ],
        [platform("epic")],
        [
            series("epic.login", EU, window={Out.HTTP_ERROR: 3}, recent=(Out.HTTP_ERROR,) * 3),
            series("epic.multiplayer", EU, window={Out.TIMEOUT: 3}, recent=(Out.TIMEOUT,) * 3),
            series("epic.web", EU, window={Out.SUCCESS: 10}, recent=(Out.SUCCESS,) * 3),
        ],
    )
    summary = findings_of(context)["multi_component:epic"]
    assert summary.affected_categories == ["login", "multiplayer"]
    assert summary.severity is Severity.CRITICAL


def test_official_operational_status_contradicted_by_checks_is_a_divergence() -> None:
    context = build(
        [check("epic.login", "epic", Cat.LOGIN)],
        [
            platform(
                "epic",
                has_official_source=True,
                official_status=HealthStatus.OPERATIONAL,
                last_poll_at=NOW,
                last_success_at=NOW - timedelta(minutes=1),
            )
        ],
        [series("epic.login", EU, window={Out.HTTP_ERROR: 3}, recent=(Out.HTTP_ERROR,) * 3)],
    )
    divergence = findings_of(context)["official_vs_observed:epic"]
    assert divergence.severity is Severity.WARNING
    assert divergence.correlation_note == render("correlation.note")


def test_official_incident_with_healthy_checks_is_reported_as_not_observed() -> None:
    incident = OfficialIncidentRef(
        id=7, platform_id="epic", title=untranslated("Login issues"), impact=IncidentImpact.MAJOR
    )
    context = build(
        [check("epic.web", "epic", Cat.WEB)],
        [
            platform(
                "epic",
                has_official_source=True,
                official_status=HealthStatus.MAJOR_OUTAGE,
                last_poll_at=NOW,
                last_success_at=NOW,
            )
        ],
        [series("epic.web", EU, window={Out.SUCCESS: 10}, recent=(Out.SUCCESS,) * 3)],
        incidents={"epic": (incident,)},
    )
    findings = findings_of(context)
    assert findings["official_incident:epic"].severity is Severity.CRITICAL
    assert findings["official_incident:epic"].related_incident_ids == [7]
    assert findings["official_vs_observed:epic"].severity is Severity.INFO


def test_a_regional_anomaly_needs_two_monitored_regions() -> None:
    web = check("epic.web", "epic", Cat.WEB)
    failing = series("epic.web", EU, window={Out.HTTP_ERROR: 3}, recent=(Out.HTTP_ERROR,) * 3)
    healthy_elsewhere = series("epic.web", NA, window={Out.SUCCESS: 10}, recent=(Out.SUCCESS,) * 3)
    two_regions = build([web], [platform("epic")], [failing, healthy_elsewhere], probes=(EU, NA))
    assert "regional:epic.web" in findings_of(two_regions)

    one_region = build([web], [platform("epic")], [failing])
    gaps = findings_of(one_region)["check_unavailable:epic.web"].missing_information
    assert render("gap.single_region") in gaps


def test_cross_platform_correlation_needs_anomalies_on_two_platforms() -> None:
    down = (Out.HTTP_ERROR,) * 3
    context = build(
        [check("a.web", "a", Cat.WEB), check("b.web", "b", Cat.WEB)],
        [platform("a"), platform("b")],
        [
            series("a.web", EU, window={Out.HTTP_ERROR: 3}, recent=down),
            series("b.web", EU, window={Out.HTTP_ERROR: 3}, recent=down),
        ],
    )
    cross = findings_of(context)["cross_platform:a+b"]
    assert cross.platforms_involved == ["a", "b"]
    assert cross.confidence is ConfidenceLevel.LOW


def test_an_official_source_that_stopped_updating_is_flagged_but_never_polled_is_not() -> None:
    stale = platform(
        "epic",
        has_official_source=True,
        last_poll_at=NOW - timedelta(hours=1),
        last_success_at=NOW - timedelta(hours=2),
        last_error="HTTP 503",
    )
    never_polled = platform("psn", has_official_source=True)
    context = build([], [stale, never_polled], [])
    assert set(findings_of(context)) == {"stale_source:epic"}
