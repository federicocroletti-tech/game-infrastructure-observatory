from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from observatory.agent.__main__ import flush
from observatory.agent.buffer import MeasurementBuffer
from observatory.agent.client import CentralApiError, SubmitResponse
from observatory.domain.enums import CheckOutcome
from observatory.monitoring.models import CheckResult

T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def result(minute: int) -> CheckResult:
    return CheckResult(
        check_id="steam.store",
        measured_at=T0 + timedelta(minutes=minute),
        target="https://store.steampowered.com/",
        outcome=CheckOutcome.SUCCESS,
    )


def test_buffer_drops_oldest_when_full_and_counts_it() -> None:
    buffer = MeasurementBuffer(limit=2)
    for minute in range(3):
        buffer.add(result(minute))
    assert buffer.dropped == 1
    assert [item.measured_at.minute for item in buffer.take(10)] == [1, 2]


def test_restore_keeps_chronological_order() -> None:
    buffer = MeasurementBuffer(limit=10)
    for minute in range(4):
        buffer.add(result(minute))
    batch = buffer.take(2)
    buffer.restore(batch)
    assert [item.measured_at.minute for item in buffer.take(10)] == [0, 1, 2, 3]


class FakeApi:
    def __init__(self, error: CentralApiError | None = None) -> None:
        self.error = error
        self.batches: list[int] = []

    async def submit(self, batch: list[CheckResult]) -> SubmitResponse:
        if self.error:
            raise self.error
        self.batches.append(len(batch))
        return SubmitResponse(accepted=len(batch), rejected=[])


@pytest.mark.anyio
async def test_flush_sends_batches() -> None:
    buffer = MeasurementBuffer(limit=10)
    for minute in range(5):
        buffer.add(result(minute))
    api = FakeApi()
    await flush(api, buffer, batch_size=2)  # type: ignore[arg-type]
    assert api.batches == [2, 2, 1]
    assert len(buffer) == 0


@pytest.mark.anyio
async def test_transient_failure_keeps_results_for_the_next_flush() -> None:
    buffer = MeasurementBuffer(limit=10)
    buffer.add(result(0))
    with pytest.raises(CentralApiError):
        await flush(FakeApi(CentralApiError("down", status_code=503)), buffer, 10)  # type: ignore[arg-type]
    assert len(buffer) == 1


@pytest.mark.anyio
async def test_permanent_failure_drops_the_batch_instead_of_looping() -> None:
    buffer = MeasurementBuffer(limit=10)
    buffer.add(result(0))
    await flush(FakeApi(CentralApiError("bad", status_code=422)), buffer, 10)  # type: ignore[arg-type]
    assert len(buffer) == 0
