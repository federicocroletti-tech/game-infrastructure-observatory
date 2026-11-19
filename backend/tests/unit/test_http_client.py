from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from observatory.http.client import (
    FetchError,
    HostRateLimiter,
    RetryPolicy,
    build_ssl_context,
    parse_retry_after,
)
from tests.helpers import RecordingSleep, make_http

URL = "https://status.example.com/api/v2/summary.json"


def sequence(*responses: httpx.Response | Exception) -> list[httpx.Response | Exception]:
    return list(responses)


def handler_from(items: list[httpx.Response | Exception]):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        item = items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return handler


pytestmark = pytest.mark.anyio


async def test_transient_error_is_retried_with_backoff() -> None:
    items = sequence(httpx.Response(503), httpx.Response(200, json={"ok": True}))
    http, sleep, client = make_http(handler_from(items))
    async with client:
        result = await http.get_json(URL, request_timeout=5)
    assert result.data == {"ok": True}
    assert result.attempts == 2
    assert len(sleep.calls) == 1
    assert 0.5 <= sleep.calls[0] <= 1.0


async def test_retry_after_is_honoured_and_capped() -> None:
    items = sequence(
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(429, headers={"Retry-After": "600"}),
        httpx.Response(200, json={}),
    )
    http, sleep, client = make_http(handler_from(items))
    async with client:
        await http.get_json(URL, request_timeout=5)
    assert sleep.calls == [7.0, 30.0]


async def test_client_errors_are_not_retried() -> None:
    http, sleep, client = make_http(handler_from(sequence(httpx.Response(404))))
    async with client:
        with pytest.raises(FetchError) as error:
            await http.get_json(URL, request_timeout=5)
    assert (error.value.status_code, error.value.attempts, sleep.calls) == (404, 1, [])


async def test_gives_up_after_max_retries() -> None:
    items = sequence(*(httpx.ConnectTimeout("timed out") for _ in range(3)))
    http, sleep, client = make_http(handler_from(items), max_retries=2)
    async with client:
        with pytest.raises(FetchError) as error:
            await http.get_json(URL, request_timeout=5)
    assert error.value.attempts == 3
    assert len(sleep.calls) == 2
    assert "ConnectTimeout" in error.value.message


async def test_tls_failures_are_not_retried() -> None:
    tls_error = httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
    http, sleep, client = make_http(handler_from(sequence(tls_error)))
    async with client:
        with pytest.raises(FetchError):
            await http.get_json(URL, request_timeout=5)
    assert sleep.calls == []


async def test_invalid_json_is_an_error() -> None:
    http, _, client = make_http(handler_from(sequence(httpx.Response(200, text="<html>"))))
    async with client:
        with pytest.raises(FetchError, match="not valid JSON"):
            await http.get_json(URL, request_timeout=5)


async def test_rate_limiter_spaces_requests_to_the_same_host() -> None:
    now = [100.0]
    sleep = RecordingSleep()
    limiter = HostRateLimiter(2.0, clock=lambda: now[0], sleep=sleep)
    assert await limiter.acquire("a.example") == 0
    assert await limiter.acquire("a.example") == 2.0
    assert await limiter.acquire("b.example") == 0
    now[0] = 110.0
    assert await limiter.acquire("a.example") == 0
    assert sleep.calls == [2.0]


def test_backoff_grows_exponentially_with_bounded_jitter() -> None:
    policy = RetryPolicy(max_retries=5, backoff_base_seconds=1, backoff_max_seconds=8)
    assert [policy.backoff(n, rng=lambda: 0.0) for n in (1, 2, 3, 4, 5)] == [0.5, 1, 2, 4, 4]
    assert [policy.backoff(n, rng=lambda: 1.0) for n in (1, 2, 3, 4, 5)] == [1, 2, 4, 8, 8]


def test_parse_retry_after() -> None:
    now = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
    assert parse_retry_after("12") == 12.0
    assert parse_retry_after("Wed, 18 Nov 2026 12:00:30 GMT", now) == 30.0
    assert parse_retry_after("soon") is None
    assert parse_retry_after(None) is None


def test_tls_verification_is_always_enabled() -> None:
    for store in ("certifi", "system"):
        context = build_ssl_context(store)  # type: ignore[arg-type]
        assert context.check_hostname
        assert context.verify_mode.name == "CERT_REQUIRED"
