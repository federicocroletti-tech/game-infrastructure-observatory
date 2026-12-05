"""Pure ASGI middlewares (no BaseHTTPMiddleware: streaming and contextvars stay intact)."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from observatory.logs import request_id_ctx

logger = logging.getLogger("observatory.api.access")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_QUIET_PATHS = ("/api/v1/health/live",)


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return str(value.decode("latin-1"))
    return None


class RequestContextMiddleware:
    """Request ID propagation, structured access log and baseline security headers."""

    def __init__(self, app: ASGIApp, *, log_client_ip: bool = False) -> None:
        self.app = app
        self.log_client_ip = log_client_ip

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = _header(scope, b"x-request-id")
        request_id = incoming if incoming and _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            path = scope.get("path", "")
            level = logging.WARNING if status_code >= 500 else logging.INFO
            if path.startswith(_QUIET_PATHS) and status_code < 400:
                level = logging.DEBUG
            client = scope.get("client")
            logger.log(
                level,
                "http_request",
                extra={
                    "method": scope.get("method"),
                    "path": path,
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "client": client[0] if client and self.log_client_ip else None,
                },
            )
            request_id_ctx.reset(token)


class FixedWindowLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, max_clients: int = 10_000) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_clients = max_clients
        self._counters: dict[str, tuple[float, int]] = {}

    def hit(self, client: str, now: float) -> float | None:
        """Register a request; return seconds to wait if the client is over the limit."""
        window_start = now - (now % self.window)
        started, count = self._counters.get(client, (window_start, 0))
        if started != window_start:
            started, count = window_start, 0
        if count >= self.limit:
            return started + self.window - now
        if len(self._counters) >= self.max_clients and client not in self._counters:
            self._counters = {
                key: value for key, value in self._counters.items() if value[0] == window_start
            }
        self._counters[client] = (started, count + 1)
        return None


class RateLimitMiddleware:
    """Per-client request budget (in-memory, per process). Health endpoints are exempt."""

    def __init__(
        self, app: ASGIApp, *, limit_per_minute: int, exempt_prefixes: tuple[str, ...] = ()
    ) -> None:
        self.app = app
        self.limiter = FixedWindowLimiter(limit_per_minute) if limit_per_minute > 0 else None
        self.exempt = exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or self.limiter is None
            or scope.get("method") == "OPTIONS"
            or scope.get("path", "").startswith(self.exempt)
        ):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        retry_after = self.limiter.hit(client[0] if client else "unknown", time.monotonic())
        if retry_after is None:
            await self.app(scope, receive, send)
            return
        wait = max(1, int(retry_after + 0.999))
        request_id = scope.get("state", {}).get("request_id")
        body = json.dumps(
            {
                "error": {
                    "code": "rate_limited",
                    "message": "too many requests, slow down",
                    "request_id": request_id,
                }
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"retry-after", str(wait).encode()),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
