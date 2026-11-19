"""Polite, resilient outbound HTTP.

- TLS verification is always on; only the trust store is configurable.
- Retries only for idempotent GETs on transient failures, with exponential backoff and jitter.
- ``Retry-After`` is honoured (capped) so the monitored platforms are never hammered.
- A per-host limiter spaces request starts to the same host.
"""

from __future__ import annotations

import asyncio
import logging
import random
import ssl
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Literal

import certifi
import httpx

from observatory.config import ProbeSettings
from observatory.http.errors import describe, is_tls_failure
from observatory.timeutils import utcnow

logger = logging.getLogger(__name__)

TrustStore = Literal["certifi", "system"]
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
_TRANSIENT_ERRORS: tuple[type[Exception], ...] = (
    httpx.TimeoutException,
    httpx.ConnectError,
    httpx.ReadError,
    httpx.RemoteProtocolError,
)

Sleep = Callable[[float], Awaitable[None]]


def build_ssl_context(trust_store: TrustStore, ca_bundle: Path | None = None) -> ssl.SSLContext:
    if trust_store == "system":
        context = ssl.create_default_context()
    else:
        context = ssl.create_default_context(cafile=certifi.where())
    if ca_bundle is not None:
        context.load_verify_locations(cafile=str(ca_bundle))
    return context


def create_async_client(settings: ProbeSettings, *, keepalive: bool) -> httpx.AsyncClient:
    """Shared client factory. Synthetic checks disable keep-alive so that every sample measures
    a full DNS + TCP + TLS setup instead of reusing a warm connection."""
    return httpx.AsyncClient(
        verify=build_ssl_context(settings.http_tls_trust_store, settings.http_ca_bundle),
        headers={"User-Agent": settings.user_agent},
        limits=httpx.Limits(
            max_connections=max(4, settings.synthetic_concurrency * 2),
            max_keepalive_connections=4 if keepalive else 0,
        ),
        timeout=httpx.Timeout(settings.synthetic_timeout_seconds),
        follow_redirects=False,
        max_redirects=5,
    )


class HostRateLimiter:
    """Guarantees a minimum interval between request starts to the same host."""

    def __init__(
        self,
        min_interval_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._min_interval = min_interval_seconds
        self._clock = clock
        self._sleep = sleep
        self._next_slot: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def acquire(self, host: str) -> float:
        """Wait for the host's next free slot. Returns the time waited, in seconds."""
        if self._min_interval <= 0:
            return 0.0
        async with self._lock:
            now = self._clock()
            slot = max(now, self._next_slot.get(host, now))
            self._next_slot[host] = slot + self._min_interval
        delay = slot - now
        if delay > 0:
            await self._sleep(delay)
        return max(delay, 0.0)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_retries: int = 3
    backoff_base_seconds: float = 1.0
    backoff_max_seconds: float = 30.0

    def backoff(
        self,
        retry_number: int,
        retry_after: float | None = None,
        rng: Callable[[], float] = random.random,
    ) -> float:
        """Exponential backoff with "equal jitter"; a server ``Retry-After`` wins (capped)."""
        if retry_after is not None:
            return min(max(retry_after, 0.0), self.backoff_max_seconds)
        ceiling = min(
            self.backoff_max_seconds, self.backoff_base_seconds * 2.0 ** (retry_number - 1)
        )
        return ceiling / 2 + rng() * ceiling / 2


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        return None
    return max(0.0, (moment - (now or utcnow())).total_seconds())


@dataclass(frozen=True, slots=True)
class FetchResult:
    url: str
    status_code: int
    data: Any
    attempts: int
    duration_ms: float


class FetchError(Exception):
    def __init__(
        self,
        message: str,
        *,
        url: str,
        attempts: int,
        duration_ms: float,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.url = url
        self.attempts = attempts
        self.duration_ms = duration_ms
        self.status_code = status_code


class ResilientHttpClient:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        retry: RetryPolicy,
        limiter: HostRateLimiter,
        sleep: Sleep = asyncio.sleep,
        max_response_bytes: int = 5_000_000,
    ) -> None:
        self._client = client
        self._retry = retry
        self._limiter = limiter
        self._sleep = sleep
        self._max_bytes = max_response_bytes

    async def get_json(self, url: str, *, request_timeout: float) -> FetchResult:
        started = time.perf_counter()
        attempt = 0

        def elapsed_ms() -> float:
            return (time.perf_counter() - started) * 1000

        while True:
            attempt += 1
            await self._limiter.acquire(httpx.URL(url).host)
            status: int | None = None
            retry_after: float | None = None
            try:
                response = await self._client.get(
                    url, timeout=request_timeout, headers={"Accept": "application/json"}
                )
            except _TRANSIENT_ERRORS as exc:
                error = describe(exc)
                if is_tls_failure(exc):
                    raise FetchError(
                        error, url=url, attempts=attempt, duration_ms=elapsed_ms()
                    ) from exc
            except httpx.HTTPError as exc:
                raise FetchError(
                    describe(exc), url=url, attempts=attempt, duration_ms=elapsed_ms()
                ) from exc
            else:
                status = response.status_code
                if status == 200:
                    return self._decode(response, url, attempt, elapsed_ms())
                error = f"HTTP {status}"
                if status not in RETRYABLE_STATUSES:
                    raise FetchError(
                        error,
                        url=url,
                        attempts=attempt,
                        duration_ms=elapsed_ms(),
                        status_code=status,
                    )
                retry_after = parse_retry_after(response.headers.get("Retry-After"))

            if attempt > self._retry.max_retries:
                raise FetchError(
                    error, url=url, attempts=attempt, duration_ms=elapsed_ms(), status_code=status
                )
            delay = self._retry.backoff(attempt, retry_after)
            logger.warning(
                "http_retry_scheduled",
                extra={"url": url, "attempt": attempt, "error": error, "delay_s": round(delay, 2)},
            )
            await self._sleep(delay)

    def _decode(
        self, response: httpx.Response, url: str, attempts: int, duration_ms: float
    ) -> FetchResult:
        if len(response.content) > self._max_bytes:
            raise FetchError(
                f"response larger than {self._max_bytes} bytes",
                url=url,
                attempts=attempts,
                duration_ms=duration_ms,
                status_code=response.status_code,
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise FetchError(
                "response is not valid JSON",
                url=url,
                attempts=attempts,
                duration_ms=duration_ms,
                status_code=response.status_code,
            ) from exc
        return FetchResult(
            url=url,
            status_code=response.status_code,
            data=data,
            attempts=attempts,
            duration_ms=duration_ms,
        )
