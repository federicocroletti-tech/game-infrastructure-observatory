"""Execute a synthetic check and measure each phase of the request.

Timings (milliseconds, all measured by this process):
- ``dns_ms``: dedicated ``getaddrinfo`` lookup before the request;
- ``connect_ms`` / ``tls_ms``: TCP connect and TLS handshake of the first hop (httpcore trace);
- ``ttfb_ms``: from the start of the measurement to the first response headers;
- ``total_ms``: whole measurement, redirects and body read (up to ``max_body_bytes``) included.
Keep-alive is disabled on the client, so every sample performs a full connection setup.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

import httpx

from observatory.catalog.schema import CheckSpec
from observatory.domain.enums import NETWORK_FAILURE_OUTCOMES, CheckOutcome
from observatory.http.client import HostRateLimiter
from observatory.monitoring.classifier import Classification, classify_exception, classify_response
from observatory.monitoring.models import CheckResult
from observatory.timeutils import utcnow

logger = logging.getLogger(__name__)

Resolver = Callable[[str, int], Awaitable[list[tuple[Any, ...]]]]


async def system_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
    return await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)


def _ms(seconds: float) -> float:
    return round(seconds * 1000, 2)


class _TraceRecorder:
    """Collects httpcore trace events; only the first hop's connection phases are kept."""

    def __init__(self, origin: float) -> None:
        self._origin = origin
        self._started: dict[str, float] = {}
        self.connect_ms: float | None = None
        self.tls_ms: float | None = None
        self.ttfb_ms: float | None = None

    async def __call__(self, event_name: str, info: dict[str, Any]) -> None:
        now = time.perf_counter()
        name, _, phase = event_name.rpartition(".")
        if phase == "started":
            self._started.setdefault(name, now)
            return
        if phase != "complete":
            return
        started = self._started.get(name)
        if name.endswith("connect_tcp") and self.connect_ms is None and started is not None:
            self.connect_ms = _ms(now - started)
        elif name.endswith("start_tls") and self.tls_ms is None and started is not None:
            self.tls_ms = _ms(now - started)
        elif name.endswith("receive_response_headers") and self.ttfb_ms is None:
            self.ttfb_ms = _ms(now - self._origin)


class SyntheticRunner:
    def __init__(
        self,
        client: httpx.AsyncClient,
        limiter: HostRateLimiter,
        *,
        max_body_bytes: int,
        retries: int = 0,
        clock: Callable[[], datetime] = utcnow,
        resolver: Resolver = system_resolver,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._limiter = limiter
        self._max_body_bytes = max_body_bytes
        self._retries = retries
        self._clock = clock
        self._resolver = resolver
        self._sleep = sleep

    async def run(self, spec: CheckSpec) -> CheckResult:
        attempt = 0
        while True:
            attempt += 1
            result = await self._attempt(spec, attempt)
            if (
                attempt > self._retries
                or result.outcome not in NETWORK_FAILURE_OUTCOMES
                or result.outcome is CheckOutcome.TLS_ERROR
            ):
                return result
            await self._sleep(min(2.0 * attempt, 5.0))

    async def _attempt(self, spec: CheckSpec, attempt: int) -> CheckResult:
        url = httpx.URL(spec.url)
        host = url.host
        await self._limiter.acquire(host)

        measured_at = self._clock()
        origin = time.perf_counter()
        trace = _TraceRecorder(origin)
        fields: dict[str, Any] = {
            "check_id": spec.id,
            "measured_at": measured_at,
            "target": spec.url,
            "attempts": attempt,
        }
        classification: Classification
        try:
            async with asyncio.timeout(spec.timeout_seconds):
                dns_started = time.perf_counter()
                addresses = await self._resolver(host, url.port or 443)
                fields["dns_ms"] = _ms(time.perf_counter() - dns_started)
                fields["resolved_ip"] = str(addresses[0][4][0]) if addresses else None
                classification = await self._request(spec, trace, fields)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            classification = classify_exception(exc)
            if classification.outcome is CheckOutcome.PROBE_ERROR:
                logger.warning(
                    "synthetic_probe_error",
                    extra={"check": spec.id, "error": classification.message},
                    exc_info=True,
                )

        fields.update(
            outcome=classification.outcome,
            error_type=classification.error_type,
            error_message=classification.message[:1024] if classification.message else None,
            connect_ms=trace.connect_ms,
            tls_ms=trace.tls_ms,
            ttfb_ms=trace.ttfb_ms,
            total_ms=_ms(time.perf_counter() - origin),
        )
        return CheckResult.model_validate(fields)

    async def _request(
        self, spec: CheckSpec, trace: _TraceRecorder, fields: dict[str, Any]
    ) -> Classification:
        request = self._client.build_request(
            spec.method,
            spec.url,
            timeout=httpx.Timeout(spec.timeout_seconds),
            extensions={"trace": trace},
        )
        response = await self._client.send(
            request, stream=True, follow_redirects=spec.follow_redirects
        )
        try:
            body, truncated = await self._read_limited(response)
        finally:
            await response.aclose()
        fields["http_status"] = response.status_code
        fields["redirect_count"] = len(response.history)
        fields["response_bytes"] = len(body)
        return classify_response(
            response.status_code, response.headers, body, truncated=truncated, spec=spec
        )

    async def _read_limited(self, response: httpx.Response) -> tuple[bytes, bool]:
        if response.request.method == "HEAD":
            return b"", False
        buffer = bytearray()
        async for chunk in response.aiter_bytes():
            buffer.extend(chunk)
            if len(buffer) > self._max_body_bytes:
                return bytes(buffer[: self._max_body_bytes]), True
        return bytes(buffer), False
