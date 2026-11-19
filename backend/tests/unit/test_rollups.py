from __future__ import annotations

from datetime import UTC, datetime

import pytest

from observatory.services.rollups import RollupWindow, rollup_window

NOW = datetime(2026, 11, 19, 10, 40, tzinfo=UTC)
CURRENT_HOUR = datetime(2026, 11, 19, 10, tzinfo=UTC)
RAW_HORIZON = datetime(2026, 11, 5, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    ("latest_bucket", "expected_start"),
    [
        pytest.param(None, RAW_HORIZON, id="first-run-backfills-the-raw-retention"),
        pytest.param(
            datetime(2026, 11, 19, 9, tzinfo=UTC),
            datetime(2026, 11, 19, 7, tzinfo=UTC),
            id="recent-data-recomputes-the-late-arrival-window",
        ),
        pytest.param(
            datetime(2026, 11, 19, 1, tzinfo=UTC),
            datetime(2026, 11, 19, 1, tzinfo=UTC),
            id="after-downtime-resumes-from-the-latest-bucket",
        ),
        pytest.param(
            datetime(2026, 10, 1, 3, tzinfo=UTC),
            RAW_HORIZON,
            id="never-reaches-beyond-the-raw-retention",
        ),
    ],
)
def test_rollup_window(latest_bucket: datetime | None, expected_start: datetime) -> None:
    window = rollup_window(now=NOW, latest_bucket=latest_bucket, raw_retention_days=14)
    assert window == RollupWindow(start=expected_start, end=CURRENT_HOUR)
