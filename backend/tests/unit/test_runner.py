from __future__ import annotations

import asyncio
import socket
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from observatory.catalog.schema import CheckAssertions, CheckSpec
from observatory.domain.enums import CheckOutcome, ComponentCategory
from observatory.http.client import HostRateLimiter
from observatory.monitoring.runner import SyntheticRunner
from tests.helpers import RecordingSleep

pytestmark = pytest.mark.anyio
NOW = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def spec(url: str = "https://www.example.com/", timeout: float = 5, **assertions: Any) -> CheckSpec:
    return CheckSpec(
        id="steam.store",
        platform_id="steam",
        category=ComponentCategory.WEB,
        url=url,
        method="GET",
        expected_statuses=(200,),
        follow_redirects=True,
        timeout_seconds=timeout,
        interval_seconds=60,
        assertions=CheckAssertions.model_validate(assertions),
    )


async def fake_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.7", port))]


async def failing_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
    raise socket.gaierror(11001, "getaddrinfo failed")


def runner(
    handler: Any, *, resolver: Any = fake_resolver, max_body_bytes: int = 4096, retries: int = 0
) -> tuple[SyntheticRunner, httpx.AsyncClient, RecordingSleep]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sleep = RecordingSleep()
    return (
        SyntheticRunner(
            client,
            HostRateLimiter(0),
            max_body_bytes=max_body_bytes,
            retries=retries,
            clock=lambda: NOW,
            resolver=resolver,
            sleep=sleep,
        ),
        client,
        sleep,
    )


async def test_successful_check_records_timings_and_metadata() -> None:
    check_runner, client, _ = runner(lambda request: httpx.Response(200, text="hello"))
    async with client:
        result = await check_runner.run(spec())
    assert result.outcome is CheckOutcome.SUCCESS
    assert (result.http_status, result.response_bytes, result.resolved_ip) == (
        200,
        5,
        "203.0.113.7",
    )
    assert result.measured_at == NOW
    assert result.dns_ms is not None
    assert result.total_ms is not None
    assert result.attempts == 1


async def test_dns_failure_is_reported_without_http_request() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200)

    check_runner, client, _ = runner(handler, resolver=failing_resolver)
    async with client:
        result = await check_runner.run(spec())
    assert result.outcome is CheckOutcome.DNS_ERROR
    assert result.http_status is None
    assert calls == []


async def test_total_time_budget_is_enforced() -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(2)
        return httpx.Response(200)

    check_runner, client, _ = runner(slow)
    async with client:
        result = await check_runner.run(spec(timeout=0.05))
    assert (result.outcome, result.error_type) == (CheckOutcome.TIMEOUT, "total_timeout")
    assert result.total_ms is not None
    assert result.total_ms < 1000


async def test_body_read_is_capped() -> None:
    check_runner, client, _ = runner(
        lambda request: httpx.Response(200, content=b"x" * 50_000), max_body_bytes=1024
    )
    async with client:
        result = await check_runner.run(spec())
    assert result.response_bytes == 1024
    assert result.outcome is CheckOutcome.SUCCESS


async def test_redirects_are_followed_and_counted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(301, headers={"Location": "https://www.example.com/en/"})
        return httpx.Response(200)

    check_runner, client, _ = runner(handler)
    async with client:
        result = await check_runner.run(spec())
    assert (result.outcome, result.redirect_count) == (CheckOutcome.SUCCESS, 1)


async def test_untrusted_certificate_is_inconclusive() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate in certificate chain"
        )

    check_runner, client, _ = runner(handler)
    async with client:
        result = await check_runner.run(spec())
    assert result.outcome is CheckOutcome.UNTRUSTED_CERTIFICATE
    assert not result.outcome.is_failure


async def test_network_failures_are_retried_when_configured() -> None:
    responses: list[Exception | httpx.Response] = [
        httpx.ConnectError("connection reset"),
        httpx.Response(200),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    check_runner, client, sleep = runner(handler, retries=1)
    async with client:
        result = await check_runner.run(spec())
    assert (result.outcome, result.attempts) == (CheckOutcome.SUCCESS, 2)
    assert sleep.calls == [2.0]


async def test_http_errors_are_not_retried() -> None:
    check_runner, client, sleep = runner(lambda request: httpx.Response(503), retries=2)
    async with client:
        result = await check_runner.run(spec())
    assert (result.outcome, result.attempts, sleep.calls) == (CheckOutcome.HTTP_ERROR, 1, [])
