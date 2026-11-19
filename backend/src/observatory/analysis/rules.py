"""Deterministic correlation rules: pure functions from an ``AnalysisContext`` to findings.

A finding states what is observed, the evidence behind it and hypotheses ranked by likelihood. It
never presents a root cause as certain: correlation is not causation, so each text also says what
is still missing before a conclusion can be drawn.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from observatory.analysis import narrative
from observatory.analysis.context import (
    AnalysisContext,
    CheckRef,
    OfficialIncidentRef,
    PlatformRef,
    SeriesStats,
)
from observatory.config import Settings
from observatory.domain.enums import (
    NETWORK_FAILURE_OUTCOMES,
    AnalysisScope,
    CheckOutcome,
    ComponentCategory,
    ConfidenceLevel,
    HealthStatus,
    IncidentImpact,
    Severity,
)
from observatory.domain.i18n import LocalizedText, untranslated
from observatory.domain.status import SampleView, synthetic_check_status

LATENCY_NOISE_MS = 200.0  # smaller absolute differences are measurement noise
MAJORITY = 0.5  # share of failed samples that marks a probe as failing for a platform
NETWORK_SHARE = 0.8  # share of failures that must be network-level to suspect the probe
CRITICAL_FAILURE_RATE = 0.5
TLS_MIN_CHECKS = 2  # untrusted certificates on a single target may be a target problem
CROSS_PLATFORM_SIGNALS = frozenset(
    {
        "check_unavailable",
        "error_rate_increase",
        "latency_regression",
        "official_incident",
        "official_vs_observed",
    }
)
CONFIDENCE_SCORE: dict[ConfidenceLevel, float] = {
    ConfidenceLevel.HIGH: 0.85,
    ConfidenceLevel.MEDIUM: 0.6,
    ConfidenceLevel.LOW: 0.35,
}
_NOT_AVAILABLE: LocalizedText = {"en": "n/a", "it": "n/d"}
_SEVERITY_ORDER = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}


@dataclass(frozen=True, slots=True)
class Thresholds:
    min_samples: int
    error_rate: float
    latency_factor: float
    degraded_latency_ms: float
    official_stale_after: timedelta

    @classmethod
    def from_settings(cls, settings: Settings) -> Thresholds:
        return cls(
            min_samples=settings.analysis_min_samples,
            error_rate=settings.analysis_error_rate_threshold,
            latency_factor=settings.analysis_latency_factor,
            degraded_latency_ms=settings.synthetic_degraded_latency_ms,
            official_stale_after=timedelta(seconds=settings.official_stale_after_seconds),
        )


@dataclass(frozen=True, slots=True)
class Finding:
    """A rule outcome, ready to be persisted. ``fingerprint`` identifies it across runs."""

    fingerprint: str
    rule: str
    scope: AnalysisScope
    severity: Severity
    confidence: ConfidenceLevel
    title: LocalizedText
    summary: LocalizedText
    platform_id: str | None = None
    symptoms: list[LocalizedText] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    possible_causes: list[dict[str, Any]] = field(default_factory=list)
    missing_information: list[LocalizedText] = field(default_factory=list)
    correlation_note: LocalizedText | None = None
    affected_categories: list[str] = field(default_factory=list)
    affected_checks: list[str] = field(default_factory=list)
    platforms_involved: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    probes: list[str] = field(default_factory=list)
    related_incident_ids: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CheckAssessment:
    check: CheckRef
    with_data: tuple[SeriesStats, ...]
    unavailable: tuple[SeriesStats, ...]
    spiking: tuple[SeriesStats, ...]
    slow: tuple[SeriesStats, ...]

    @property
    def anomalous(self) -> bool:
        return bool(self.unavailable or self.spiking or self.slow)


def evaluate(context: AnalysisContext, thresholds: Thresholds) -> list[Finding]:
    """Run every rule. Probes with a local connectivity problem are excluded from platform rules."""
    suspect = _suspect_probes(context, thresholds)
    usable = [series for series in context.series if series.probe_id not in suspect]
    assessments = _assess_checks(context, thresholds, usable)
    affected, healthy = _category_state(assessments)
    check_findings = _check_findings(context, thresholds, assessments, affected, healthy)
    platform_findings = _platform_findings(
        context,
        thresholds,
        assessments,
        affected=affected,
        healthy=healthy,
        check_findings=check_findings,
    )
    findings = [
        *suspect.values(),
        *_tls_inspection(context),
        *check_findings,
        *platform_findings,
    ]
    return [*findings, *_cross_platform(context, findings)]


# ----------------------------------------------------------------------------- series predicates


def _unavailable(series: SeriesStats, thresholds: Thresholds) -> bool:
    status = synthetic_check_status(
        series.recent, degraded_latency_ms=thresholds.degraded_latency_ms
    )
    return status is HealthStatus.MAJOR_OUTAGE


def _error_spike(series: SeriesStats, thresholds: Thresholds) -> bool:
    now_rate = series.window.failure_rate(thresholds.min_samples)
    if now_rate is None or now_rate < thresholds.error_rate:
        return False
    before = series.baseline.failure_rate(thresholds.min_samples)
    return before is None or now_rate > before


def _latency_regressed(series: SeriesStats, thresholds: Thresholds) -> bool:
    now_ms, before_ms = series.window_median_ms, series.baseline_median_ms
    if now_ms is None or before_ms is None:
        return False
    if min(series.window.successes, series.baseline.successes) < thresholds.min_samples:
        return False
    return (
        now_ms >= before_ms * thresholds.latency_factor and now_ms - before_ms >= LATENCY_NOISE_MS
    )


def _leading_failures(recent: Sequence[SampleView]) -> int:
    streak = 0
    for sample in recent:
        if sample.outcome.is_inconclusive:
            continue
        if not sample.outcome.is_failure:
            break
        streak += 1
    return streak


# ----------------------------------------------------------------------------- probe-level rules


def _suspect_probes(context: AnalysisContext, thresholds: Thresholds) -> dict[str, Finding]:
    """A probe that fails on every platform with network errors has a local connectivity problem."""
    suspects: dict[str, Finding] = {}
    for probe in context.probes.values():
        series = [
            s
            for s in context.series
            if s.probe_id == probe.id and s.window.conclusive >= thresholds.min_samples
        ]
        platforms = {context.checks[s.check_id].platform_id for s in series}
        failing = {
            context.checks[s.check_id].platform_id
            for s in series
            if _share_failed(s, thresholds) >= MAJORITY
        }
        if len(platforms) < 2 or failing != platforms:
            continue
        failures = sum(s.window.failures for s in series)
        network = sum(s.window.count(*NETWORK_FAILURE_OUTCOMES) for s in series)
        if failures == 0 or network < NETWORK_SHARE * failures:
            continue
        suspects[probe.id] = Finding(
            fingerprint=f"probe_connectivity:{probe.id}",
            rule="probe_connectivity",
            scope=AnalysisScope.PROBE,
            severity=Severity.WARNING,
            confidence=ConfidenceLevel.MEDIUM,
            title=narrative.render("probe.title", probe=probe.name),
            summary=narrative.render(
                "probe.summary", platforms=_platform_names(context, sorted(platforms))
            ),
            possible_causes=[_cause(narrative.render("probe.cause.local"), ConfidenceLevel.MEDIUM)],
            missing_information=[narrative.render("probe.missing.other_network")],
            affected_checks=sorted({s.check_id for s in series}),
            platforms_involved=sorted(platforms),
            regions=[probe.region_id],
            probes=[probe.id],
        )
    return suspects


def _tls_inspection(context: AnalysisContext) -> list[Finding]:
    """Untrusted certificates from one probe on several targets point at the probe's network."""
    findings: list[Finding] = []
    for probe in context.probes.values():
        series = [
            s
            for s in context.series
            if s.probe_id == probe.id and s.window.count(CheckOutcome.UNTRUSTED_CERTIFICATE) > 0
        ]
        checks = sorted({s.check_id for s in series})
        if len(checks) < TLS_MIN_CHECKS:
            continue
        findings.append(
            Finding(
                fingerprint=f"tls_inspection:{probe.id}",
                rule="tls_inspection",
                scope=AnalysisScope.PROBE,
                severity=Severity.INFO,
                confidence=ConfidenceLevel.MEDIUM,
                title=narrative.render("tls.title", probe=probe.name),
                summary=narrative.render("tls.summary"),
                evidence=[
                    _evidence(
                        "observation",
                        narrative.render(
                            "tls.evidence",
                            checks=narrative.listing(context.checks[c].name for c in checks),
                        ),
                        region_id=probe.region_id,
                    )
                ],
                possible_causes=[
                    _cause(narrative.render("tls.cause.inspection"), ConfidenceLevel.HIGH),
                    _cause(narrative.render("tls.cause.roots"), ConfidenceLevel.MEDIUM),
                    _cause(narrative.render("tls.cause.interception"), ConfidenceLevel.LOW),
                ],
                missing_information=[narrative.render("tls.missing")],
                affected_checks=checks,
                platforms_involved=sorted({context.checks[c].platform_id for c in checks}),
                regions=[probe.region_id],
                probes=[probe.id],
            )
        )
    return findings


def _share_failed(series: SeriesStats, thresholds: Thresholds) -> float:
    rate = series.window.failure_rate(thresholds.min_samples)
    return 0.0 if rate is None else rate


# ----------------------------------------------------------------------------- check-level rules


def _assess_checks(
    context: AnalysisContext, thresholds: Thresholds, usable: Iterable[SeriesStats]
) -> dict[str, CheckAssessment]:
    by_check: dict[str, list[SeriesStats]] = defaultdict(list)
    for series in usable:
        by_check[series.check_id].append(series)
    assessments: dict[str, CheckAssessment] = {}
    for check in context.checks.values():
        with_data = [s for s in by_check.get(check.id, []) if s.window.conclusive > 0]
        unavailable = [s for s in with_data if _unavailable(s, thresholds)]
        spiking = [
            s for s in with_data if not _unavailable(s, thresholds) and _error_spike(s, thresholds)
        ]
        slow = [s for s in with_data if _latency_regressed(s, thresholds)]
        assessments[check.id] = CheckAssessment(
            check=check,
            with_data=tuple(with_data),
            unavailable=tuple(unavailable),
            spiking=tuple(spiking),
            slow=tuple(slow),
        )
    return assessments


def _category_state(
    assessments: dict[str, CheckAssessment],
) -> tuple[dict[str, set[ComponentCategory]], dict[str, set[ComponentCategory]]]:
    """Per platform: categories with an anomaly, and categories observed with no anomaly."""
    affected: dict[str, set[ComponentCategory]] = defaultdict(set)
    observed: dict[str, set[ComponentCategory]] = defaultdict(set)
    for assessment in assessments.values():
        platform_id = assessment.check.platform_id
        if assessment.with_data:
            observed[platform_id].add(assessment.check.category)
        if assessment.anomalous:
            affected[platform_id].add(assessment.check.category)
    healthy = {
        platform_id: categories - affected.get(platform_id, set())
        for platform_id, categories in observed.items()
    }
    return affected, healthy


def _check_findings(
    context: AnalysisContext,
    thresholds: Thresholds,
    assessments: dict[str, CheckAssessment],
    affected: dict[str, set[ComponentCategory]],
    healthy: dict[str, set[ComponentCategory]],
) -> list[Finding]:
    findings: list[Finding] = []
    for assessment in assessments.values():
        if not assessment.anomalous:
            continue
        platform_id = assessment.check.platform_id
        scope = _scope(affected.get(platform_id, set()), healthy.get(platform_id, set()))
        findings.extend(_findings_for_check(context, thresholds, assessment, scope))
    return findings


def _findings_for_check(
    context: AnalysisContext,
    thresholds: Thresholds,
    assessment: CheckAssessment,
    scope: LocalizedText,
) -> list[Finding]:
    regions_with_data = {context.probes[s.probe_id].region_id for s in assessment.with_data}
    gaps = _coverage_gaps(context, assessment.check.platform_id, regions_with_data)
    findings: list[Finding] = []
    if assessment.unavailable:
        findings.append(_check_unavailable(context, assessment, scope, gaps))
    elif assessment.spiking:
        findings.append(_error_rate(context, thresholds, assessment, scope, gaps))
    if assessment.slow:
        findings.append(_latency(context, assessment, scope, gaps))
    anomalous_regions = {
        context.probes[s.probe_id].region_id for s in (*assessment.unavailable, *assessment.spiking)
    }
    if len(regions_with_data) >= 2 and anomalous_regions and anomalous_regions != regions_with_data:
        findings.append(_regional(context, assessment, anomalous_regions, regions_with_data))
    return findings


def _check_unavailable(
    context: AnalysisContext,
    assessment: CheckAssessment,
    scope: LocalizedText,
    gaps: list[LocalizedText],
) -> Finding:
    check = assessment.check
    all_down = len(assessment.unavailable) == len(assessment.with_data)
    streaks = {s.probe_id: _leading_failures(s.recent) for s in assessment.unavailable}
    main = narrative.render(
        "check_unavailable.summary",
        check=check.name,
        probes=_probe_names(context, [s.probe_id for s in assessment.unavailable]),
        minutes=_window_minutes(context),
    )
    causes = [
        _cause(
            narrative.render("cause.platform_side"),
            ConfidenceLevel.HIGH if all_down else ConfidenceLevel.MEDIUM,
        )
    ]
    if not all_down:
        causes.append(_cause(narrative.render("cause.partial_path"), ConfidenceLevel.LOW))
    return Finding(
        fingerprint=f"check_unavailable:{check.id}",
        rule="check_unavailable",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.CRITICAL if all_down else Severity.WARNING,
        confidence=ConfidenceLevel.HIGH
        if len(assessment.unavailable) >= 2
        else ConfidenceLevel.MEDIUM,
        title=narrative.render("check_unavailable.title", check=check.name),
        summary=_compose(main, scope),
        platform_id=check.platform_id,
        symptoms=[narrative.render("check_unavailable.symptom", streak=max(streaks.values()))],
        evidence=[
            _evidence(
                "observation",
                narrative.render(
                    "check_unavailable.evidence",
                    streak=streaks[s.probe_id],
                    probe=context.probes[s.probe_id].name,
                    region=context.regions[context.probes[s.probe_id].region_id],
                ),
                check_id=check.id,
                region_id=context.probes[s.probe_id].region_id,
            )
            for s in assessment.unavailable
        ],
        possible_causes=causes,
        missing_information=gaps,
        affected_categories=[check.category.value],
        affected_checks=[check.id],
        platforms_involved=[check.platform_id],
        regions=_regions_of(context, assessment.unavailable),
        probes=sorted({s.probe_id for s in assessment.unavailable}),
    )


def _error_rate(
    context: AnalysisContext,
    thresholds: Thresholds,
    assessment: CheckAssessment,
    scope: LocalizedText,
    gaps: list[LocalizedText],
) -> Finding:
    check = assessment.check
    worst = max(s.window.failure_rate(thresholds.min_samples) or 0.0 for s in assessment.spiking)
    missing = list(gaps)
    evidence: list[dict[str, Any]] = []
    for series in assessment.spiking:
        rate = series.window.failure_rate(thresholds.min_samples) or 0.0
        before = series.baseline.failure_rate(thresholds.min_samples)
        if before is None:
            missing.append(narrative.render("gap.baseline"))
        evidence.append(
            _evidence(
                "metric",
                narrative.render(
                    "error_rate.evidence",
                    value=_percent(rate),
                    minutes=_window_minutes(context),
                    baseline=_NOT_AVAILABLE if before is None else _percent(before),
                    probe=context.probes[series.probe_id].name,
                    region=context.regions[context.probes[series.probe_id].region_id],
                ),
                metric="failure_rate",
                value=round(rate * 100, 1),
                baseline=None if before is None else round(before * 100, 1),
                unit="%",
                check_id=check.id,
                region_id=context.probes[series.probe_id].region_id,
            )
        )
    return Finding(
        fingerprint=f"error_rate_increase:{check.id}",
        rule="error_rate_increase",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.CRITICAL if worst >= CRITICAL_FAILURE_RATE else Severity.WARNING,
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("error_rate.title", check=check.name),
        summary=_compose(narrative.render("error_rate.summary", check=check.name), scope),
        platform_id=check.platform_id,
        evidence=evidence,
        possible_causes=[
            _cause(narrative.render("cause.regression"), ConfidenceLevel.MEDIUM),
            _cause(narrative.render("cause.partial_path"), ConfidenceLevel.LOW),
        ],
        missing_information=missing,
        affected_categories=[check.category.value],
        affected_checks=[check.id],
        platforms_involved=[check.platform_id],
        regions=_regions_of(context, assessment.spiking),
        probes=sorted({s.probe_id for s in assessment.spiking}),
    )


def _latency(
    context: AnalysisContext,
    assessment: CheckAssessment,
    scope: LocalizedText,
    gaps: list[LocalizedText],
) -> Finding:
    check = assessment.check
    evidence = [
        _evidence(
            "metric",
            narrative.render(
                "latency.evidence",
                value=round(series.window_median_ms or 0.0),
                minutes=_window_minutes(context),
                baseline=round(series.baseline_median_ms or 0.0),
                probe=context.probes[series.probe_id].name,
                region=context.regions[context.probes[series.probe_id].region_id],
            ),
            metric="latency_median_ms",
            value=round(series.window_median_ms or 0.0),
            baseline=round(series.baseline_median_ms or 0.0),
            unit="ms",
            check_id=check.id,
            region_id=context.probes[series.probe_id].region_id,
        )
        for series in assessment.slow
    ]
    return Finding(
        fingerprint=f"latency_regression:{check.id}",
        rule="latency_regression",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.WARNING,
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("latency.title", check=check.name),
        summary=_compose(narrative.render("latency.summary", check=check.name), scope),
        platform_id=check.platform_id,
        evidence=evidence,
        possible_causes=[
            _cause(narrative.render("cause.slow_path"), ConfidenceLevel.MEDIUM),
            _cause(narrative.render("cause.regression"), ConfidenceLevel.LOW),
        ],
        missing_information=gaps,
        affected_categories=[check.category.value],
        affected_checks=[check.id],
        platforms_involved=[check.platform_id],
        regions=_regions_of(context, assessment.slow),
        probes=sorted({s.probe_id for s in assessment.slow}),
    )


def _regional(
    context: AnalysisContext,
    assessment: CheckAssessment,
    anomalous: set[str],
    with_data: set[str],
) -> Finding:
    check = assessment.check
    affected_names = _region_names(context, anomalous)
    healthy_names = _region_names(context, with_data - anomalous)
    return Finding(
        fingerprint=f"regional:{check.id}",
        rule="regional",
        scope=AnalysisScope.REGION,
        severity=Severity.WARNING,
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("regional.title", check=check.name, regions=affected_names),
        summary=narrative.render("regional.summary"),
        platform_id=check.platform_id,
        evidence=[
            _evidence(
                "observation",
                narrative.render("regional.evidence", regions=affected_names, others=healthy_names),
                check_id=check.id,
            )
        ],
        possible_causes=[_cause(narrative.render("cause.regional"), ConfidenceLevel.MEDIUM)],
        affected_categories=[check.category.value],
        affected_checks=[check.id],
        platforms_involved=[check.platform_id],
        regions=sorted(anomalous),
    )


def _coverage_gaps(
    context: AnalysisContext, platform_id: str, regions_with_data: set[str]
) -> list[LocalizedText]:
    gaps: list[LocalizedText] = []
    if len(regions_with_data) < 2:
        gaps.append(narrative.render("gap.single_region"))
    if not context.platforms[platform_id].has_official_source:
        gaps.append(narrative.render("gap.synthetic_only"))
    return gaps


# ----------------------------------------------------------------------------- platform-level rules


def _platform_findings(
    context: AnalysisContext,
    thresholds: Thresholds,
    assessments: dict[str, CheckAssessment],
    *,
    affected: dict[str, set[ComponentCategory]],
    healthy: dict[str, set[ComponentCategory]],
    check_findings: list[Finding],
) -> list[Finding]:
    findings: list[Finding] = []
    for platform in context.platforms.values():
        incidents = [
            item
            for item in context.official_incidents.get(platform.id, ())
            if item.impact is not IncidentImpact.NONE
        ]
        down = context.official_components_down.get(platform.id, frozenset())
        affected_categories = affected.get(platform.id, set())
        healthy_categories = healthy.get(platform.id, set())
        anomalous = [
            a for a in assessments.values() if a.check.platform_id == platform.id and a.anomalous
        ]
        fresh = _official_fresh(platform, context.now, thresholds)
        if incidents or down:
            findings.append(
                _official_incident(
                    context,
                    platform,
                    incidents,
                    down=down,
                    affected_categories=affected_categories,
                    healthy_categories=healthy_categories,
                )
            )
        if platform.official_status is HealthStatus.OPERATIONAL and fresh and anomalous:
            findings.append(_divergence_operational(context, platform, anomalous))
        elif incidents and not affected_categories and healthy_categories:
            findings.append(_divergence_incident(context, platform, incidents))
        if platform.has_official_source and platform.last_poll_at is not None and not fresh:
            findings.append(_stale_source(platform))
        if len(affected_categories) >= 2:
            findings.append(
                _multi_component(
                    context,
                    platform,
                    anomalous,
                    affected_categories=affected_categories,
                    healthy_categories=healthy_categories,
                    check_findings=check_findings,
                )
            )
    return findings


def _official_fresh(platform: PlatformRef, now: datetime, thresholds: Thresholds) -> bool:
    return (
        platform.last_success_at is not None
        and now - platform.last_success_at <= thresholds.official_stale_after
    )


def _official_incident(
    context: AnalysisContext,
    platform: PlatformRef,
    incidents: list[OfficialIncidentRef],
    *,
    down: frozenset[ComponentCategory],
    affected_categories: set[ComponentCategory],
    healthy_categories: set[ComponentCategory],
) -> Finding:
    if affected_categories:
        observed = narrative.render(
            "observed.affected", affected=narrative.categories(affected_categories)
        )
    elif healthy_categories:
        observed = narrative.render("observed.healthy")
    else:
        observed = narrative.render("observed.none")
    major = any(i.impact in (IncidentImpact.MAJOR, IncidentImpact.CRITICAL) for i in incidents)
    evidence = [
        _evidence(
            "official",
            narrative.render(
                "official_incident.evidence",
                title=item.title,
                impact=narrative.impact_label(item.impact),
            ),
        )
        for item in incidents
    ]
    if down:
        evidence.append(
            _evidence(
                "official",
                narrative.render(
                    "official_components.evidence", categories=narrative.categories(down)
                ),
            )
        )
    if incidents:
        title = narrative.render("official_incident.title", title=incidents[0].title)
        summary = narrative.render(
            "official_incident.summary",
            platform=platform.name,
            titles=narrative.listing(item.title for item in incidents),
            observed=observed,
        )
    else:
        title = narrative.render("official_components.title", platform=platform.name)
        summary = narrative.render(
            "official_components.summary",
            platform=platform.name,
            categories=narrative.categories(down),
            observed=observed,
        )
    missing = [] if affected_categories else [narrative.render("divergence.missing.coverage")]
    return Finding(
        fingerprint=f"official_incident:{platform.id}",
        rule="official_incident",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.CRITICAL if major else Severity.WARNING,
        confidence=ConfidenceLevel.HIGH,
        title=title,
        summary=summary,
        platform_id=platform.id,
        symptoms=[item.title for item in incidents],
        evidence=evidence,
        missing_information=missing,
        affected_categories=sorted(c.value for c in down),
        platforms_involved=[platform.id],
        related_incident_ids=[item.id for item in incidents],
    )


def _divergence_operational(
    context: AnalysisContext, platform: PlatformRef, anomalous: list[CheckAssessment]
) -> Finding:
    categories = {a.check.category for a in anomalous}
    series = [s for a in anomalous for s in (*a.unavailable, *a.spiking, *a.slow)]
    return Finding(
        fingerprint=f"official_vs_observed:{platform.id}",
        rule="official_vs_observed",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.WARNING,
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("divergence.title", platform=platform.name),
        summary=narrative.render(
            "divergence.operational.summary",
            platform=platform.name,
            affected=narrative.categories(categories),
        ),
        platform_id=platform.id,
        evidence=[
            _evidence(
                "observation",
                narrative.render(
                    "observed.check",
                    check=a.check.name,
                    probes=_probe_names(context, [s.probe_id for s in a.with_data]),
                ),
                check_id=a.check.id,
            )
            for a in anomalous
        ],
        missing_information=[narrative.render("divergence.missing.lag")],
        correlation_note=narrative.render("correlation.note"),
        affected_categories=sorted(c.value for c in categories),
        affected_checks=sorted(a.check.id for a in anomalous),
        platforms_involved=[platform.id],
        regions=_regions_of(context, series),
        probes=sorted({s.probe_id for s in series}),
    )


def _divergence_incident(
    context: AnalysisContext, platform: PlatformRef, incidents: list[OfficialIncidentRef]
) -> Finding:
    return Finding(
        fingerprint=f"official_vs_observed:{platform.id}",
        rule="official_vs_observed",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.INFO,
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("divergence.title", platform=platform.name),
        summary=narrative.render("divergence.incident.summary", platform=platform.name),
        platform_id=platform.id,
        missing_information=[narrative.render("divergence.missing.coverage")],
        affected_checks=[],
        platforms_involved=[platform.id],
        related_incident_ids=[item.id for item in incidents],
    )


def _stale_source(platform: PlatformRef) -> Finding:
    if platform.last_success_at is None:
        summary = narrative.render("stale.never")
    else:
        when = platform.last_success_at.strftime("%Y-%m-%d %H:%M UTC")
        summary = narrative.render("stale.summary", when=when)
    evidence: list[dict[str, Any]] = []
    if platform.last_error:
        evidence.append(
            _evidence(
                "official",
                narrative.render("stale.evidence", error=untranslated(platform.last_error)),
            )
        )
    return Finding(
        fingerprint=f"stale_source:{platform.id}",
        rule="stale_source",
        scope=AnalysisScope.PLATFORM,
        severity=Severity.WARNING,
        confidence=ConfidenceLevel.HIGH,
        title=narrative.render("stale.title", platform=platform.name),
        summary=summary,
        platform_id=platform.id,
        evidence=evidence,
        platforms_involved=[platform.id],
    )


def _multi_component(
    context: AnalysisContext,
    platform: PlatformRef,
    anomalous: list[CheckAssessment],
    *,
    affected_categories: set[ComponentCategory],
    healthy_categories: set[ComponentCategory],
    check_findings: list[Finding],
) -> Finding:
    severities = [f.severity for f in check_findings if f.platform_id == platform.id]
    series = [s for a in anomalous for s in (*a.unavailable, *a.spiking, *a.slow)]
    return Finding(
        fingerprint=f"multi_component:{platform.id}",
        rule="multi_component",
        scope=AnalysisScope.PLATFORM,
        severity=max(severities, key=_SEVERITY_ORDER.__getitem__, default=Severity.WARNING),
        confidence=ConfidenceLevel.MEDIUM,
        title=narrative.render("multi_component.title", platform=platform.name),
        summary=narrative.render(
            "multi_component.summary",
            affected=narrative.categories(affected_categories),
            scope=_scope(affected_categories, healthy_categories),
        ),
        platform_id=platform.id,
        affected_categories=sorted(c.value for c in affected_categories),
        affected_checks=sorted(a.check.id for a in anomalous),
        platforms_involved=[platform.id],
        regions=_regions_of(context, series),
        probes=sorted({s.probe_id for s in series}),
    )


def _cross_platform(context: AnalysisContext, findings: list[Finding]) -> list[Finding]:
    signals = [
        f
        for f in findings
        if f.platform_id is not None
        and f.rule in CROSS_PLATFORM_SIGNALS
        and f.severity is not Severity.INFO
    ]
    involved = sorted({f.platform_id for f in signals if f.platform_id is not None})
    if len(involved) < 2:
        return []
    return [
        Finding(
            fingerprint="cross_platform:" + "+".join(involved),
            rule="cross_platform",
            scope=AnalysisScope.CROSS_PLATFORM,
            severity=Severity.WARNING,
            confidence=ConfidenceLevel.LOW,
            title=narrative.render(
                "cross.title",
                platforms=narrative.listing(
                    untranslated(context.platforms[p].name) for p in involved
                ),
            ),
            summary=narrative.render("cross.summary"),
            correlation_note=narrative.render("correlation.note"),
            affected_categories=sorted({c for f in signals for c in f.affected_categories}),
            affected_checks=sorted({c for f in signals for c in f.affected_checks}),
            platforms_involved=involved,
        )
    ]


# ----------------------------------------------------------------------------- helpers


def _scope(affected: set[ComponentCategory], healthy: set[ComponentCategory]) -> LocalizedText:
    if not healthy:
        return narrative.render("scope.all")
    return narrative.render(
        "scope.circumscribed",
        affected=narrative.categories(affected),
        healthy=narrative.categories(healthy),
    )


def _compose(main: LocalizedText, scope: LocalizedText) -> LocalizedText:
    return {"en": f"{main['en']} {scope['en']}", "it": f"{main['it']} {scope['it']}"}


def _evidence(kind: str, text: LocalizedText, **fields: Any) -> dict[str, Any]:
    return {"kind": kind, "text": text, **fields}


def _cause(text: LocalizedText, likelihood: ConfidenceLevel) -> dict[str, Any]:
    return {"text": text, "likelihood": likelihood.value}


def _percent(rate: float) -> int:
    return round(rate * 100)


def _window_minutes(context: AnalysisContext) -> int:
    return round((context.now - context.window_start).total_seconds() / 60)


def _regions_of(context: AnalysisContext, series: Iterable[SeriesStats]) -> list[str]:
    return sorted({context.probes[s.probe_id].region_id for s in series})


def _probe_names(context: AnalysisContext, probe_ids: Iterable[str]) -> LocalizedText:
    names = sorted({context.probes[p].name for p in probe_ids})
    return narrative.listing(untranslated(name) for name in names)


def _platform_names(context: AnalysisContext, platform_ids: Iterable[str]) -> LocalizedText:
    return narrative.listing(untranslated(context.platforms[p].name) for p in platform_ids)


def _region_names(context: AnalysisContext, region_ids: Iterable[str]) -> LocalizedText:
    return narrative.listing(
        context.regions.get(region, untranslated(region)) for region in sorted(region_ids)
    )
