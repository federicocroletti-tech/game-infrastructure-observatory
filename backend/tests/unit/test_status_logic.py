from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from observatory.domain.enums import CheckOutcome, Freshness, HealthStatus, StatusBasis
from observatory.domain.status import (
    UNKNOWN_READING,
    SampleView,
    StatusReading,
    aggregate_statuses,
    compute_freshness,
    effective_reading,
    map_statuspage_component_status,
    map_statuspage_indicator,
    synthetic_check_status,
    worst_status,
)

OK = SampleView(CheckOutcome.SUCCESS, 200.0)
FAIL = SampleView(CheckOutcome.TIMEOUT, None)
BLOCKED = SampleView(CheckOutcome.BLOCKED, 50.0)
UNTRUSTED = SampleView(CheckOutcome.UNTRUSTED_CERTIFICATE, None)
S = HealthStatus


def status(samples: list[SampleView]) -> HealthStatus:
    return synthetic_check_status(samples, degraded_latency_ms=3000)


class TestSyntheticCheckStatus:
    def test_no_samples_is_unknown(self) -> None:
        assert status([]) is S.UNKNOWN

    def test_only_inconclusive_samples_are_unknown(self) -> None:
        assert status([BLOCKED, UNTRUSTED, BLOCKED]) is S.UNKNOWN

    def test_three_consecutive_failures_is_major_outage(self) -> None:
        assert status([FAIL, FAIL, FAIL, OK, OK]) is S.MAJOR_OUTAGE

    def test_inconclusive_samples_do_not_break_the_failure_streak(self) -> None:
        assert status([FAIL, BLOCKED, FAIL, FAIL, OK]) is S.MAJOR_OUTAGE

    def test_latest_failure_is_degraded(self) -> None:
        assert status([FAIL, OK, OK, OK, OK]) is S.DEGRADED

    def test_single_isolated_older_failure_stays_operational(self) -> None:
        assert status([OK, OK, FAIL, OK, OK]) is S.OPERATIONAL

    def test_two_failures_in_window_is_degraded(self) -> None:
        assert status([OK, FAIL, OK, FAIL, OK]) is S.DEGRADED

    def test_slow_latest_sample_is_degraded(self) -> None:
        assert status([SampleView(CheckOutcome.SUCCESS, 4500.0), OK]) is S.DEGRADED

    def test_failures_outside_the_window_are_ignored(self) -> None:
        assert status([OK, OK, OK, OK, OK, FAIL, FAIL, FAIL]) is S.OPERATIONAL


class TestAggregation:
    def test_unknown_only_when_nothing_is_known(self) -> None:
        assert aggregate_statuses([S.UNKNOWN, S.UNKNOWN]) is S.UNKNOWN
        assert aggregate_statuses([S.UNKNOWN, S.OPERATIONAL]) is S.OPERATIONAL

    def test_single_component_down_is_partial_not_major(self) -> None:
        assert aggregate_statuses([S.OPERATIONAL, S.MAJOR_OUTAGE]) is S.PARTIAL_OUTAGE

    def test_all_components_down_is_major(self) -> None:
        assert aggregate_statuses([S.MAJOR_OUTAGE, S.MAJOR_OUTAGE, S.UNKNOWN]) is S.MAJOR_OUTAGE

    @pytest.mark.parametrize(
        ("statuses", "expected"),
        [
            ([S.OPERATIONAL, S.DEGRADED], S.DEGRADED),
            ([S.OPERATIONAL, S.MAINTENANCE], S.MAINTENANCE),
            ([S.MAINTENANCE, S.DEGRADED], S.DEGRADED),
            ([S.OPERATIONAL, S.OPERATIONAL], S.OPERATIONAL),
        ],
    )
    def test_rollup(self, statuses: list[HealthStatus], expected: HealthStatus) -> None:
        assert aggregate_statuses(statuses) is expected

    def test_worst_status_ignores_unknown(self) -> None:
        assert worst_status([S.UNKNOWN, S.DEGRADED, S.OPERATIONAL]) is S.DEGRADED
        assert worst_status([]) is S.UNKNOWN


class TestFreshness:
    now = datetime(2026, 11, 18, 22, 0, tzinfo=UTC)

    def test_never_succeeded_is_unavailable(self) -> None:
        assert compute_freshness(None, self.now, 600) is Freshness.UNAVAILABLE

    def test_recent_is_live_old_is_stale(self) -> None:
        assert compute_freshness(self.now - timedelta(seconds=599), self.now, 600) is Freshness.LIVE
        assert (
            compute_freshness(self.now - timedelta(seconds=601), self.now, 600) is Freshness.STALE
        )


class TestEffectiveReading:
    official_live = StatusReading(S.OPERATIONAL, Freshness.LIVE, StatusBasis.OFFICIAL)
    official_stale = StatusReading(S.OPERATIONAL, Freshness.STALE, StatusBasis.OFFICIAL)
    observed_live = StatusReading(S.DEGRADED, Freshness.LIVE, StatusBasis.SYNTHETIC)

    def test_live_official_wins(self) -> None:
        assert effective_reading(self.official_live, self.observed_live) is self.official_live

    def test_live_observation_beats_stale_official(self) -> None:
        assert effective_reading(self.official_stale, self.observed_live) is self.observed_live

    def test_stale_reading_is_returned_flagged_as_stale(self) -> None:
        reading = effective_reading(self.official_stale, None)
        assert reading.freshness is Freshness.STALE

    def test_nothing_known(self) -> None:
        assert effective_reading(None, None) is UNKNOWN_READING


def test_statuspage_mappings_default_to_unknown() -> None:
    assert map_statuspage_component_status("degraded_performance") is S.DEGRADED
    assert map_statuspage_component_status("under_maintenance") is S.MAINTENANCE
    assert map_statuspage_component_status("something_new") is S.UNKNOWN
    assert map_statuspage_indicator("critical") is S.MAJOR_OUTAGE
    assert map_statuspage_indicator(None) is S.UNKNOWN
