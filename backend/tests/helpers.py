"""Test helpers (fixtures loading, fake HTTP plumbing)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from observatory.http.client import HostRateLimiter, ResilientHttpClient, RetryPolicy

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class RecordingSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def make_http(
    handler: Callable[[httpx.Request], httpx.Response], *, max_retries: int = 2
) -> tuple[ResilientHttpClient, RecordingSleep, httpx.AsyncClient]:
    sleep = RecordingSleep()
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = ResilientHttpClient(
        client,
        retry=RetryPolicy(max_retries=max_retries, backoff_base_seconds=1, backoff_max_seconds=30),
        limiter=HostRateLimiter(0),
        sleep=sleep,
    )
    return http, sleep, client


def statuspage_handler(
    overrides: dict[str, httpx.Response] | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    """Serve the Statuspage fixtures; ``overrides`` maps an endpoint file name to a response."""
    files = {
        "summary.json": "statuspage_summary.json",
        "incidents.json": "statuspage_incidents.json",
        "scheduled-maintenances.json": "statuspage_maintenances.json",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        endpoint = request.url.path.rsplit("/", 1)[-1]
        if overrides and endpoint in overrides:
            return overrides[endpoint]
        if endpoint in files:
            return httpx.Response(200, json=load_fixture(files[endpoint]))
        return httpx.Response(404)

    return handler
