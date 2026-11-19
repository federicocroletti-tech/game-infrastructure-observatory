"""Client for the probe endpoints of the central API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import BaseModel, TypeAdapter

from observatory.catalog.schema import CheckSpec
from observatory.monitoring.models import CheckResult


class ProbeSelf(BaseModel):
    id: str
    region_id: str
    name: str


class SubmitResponse(BaseModel):
    accepted: int
    rejected: list[dict[str, Any]]


class CentralApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code

    @property
    def is_permanent(self) -> bool:
        """4xx (except 408/429) will not succeed on retry: the batch must not loop forever."""
        code = self.status_code
        return code is not None and 400 <= code < 500 and code not in (408, 429)


_CHECKS = TypeAdapter(list[CheckSpec])


class CentralApiClient:
    def __init__(self, client: httpx.AsyncClient, base_url: str, token: str) -> None:
        self._client = client
        self._base = base_url.rstrip("/") + "/api/v1/probes"
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._client.request(
                method, f"{self._base}{path}", headers=self._headers, **kwargs
            )
        except httpx.HTTPError as exc:
            raise CentralApiError(f"{type(exc).__name__}: {exc}") from exc
        if response.status_code >= 400:
            raise CentralApiError(
                f"HTTP {response.status_code}: {response.text[:200]}",
                status_code=response.status_code,
            )
        return response.json()

    async def whoami(self) -> ProbeSelf:
        return ProbeSelf.model_validate(await self._request("GET", "/me"))

    async def checks(self) -> list[CheckSpec]:
        return _CHECKS.validate_python((await self._request("GET", "/checks"))["items"])

    async def submit(self, results: Sequence[CheckResult]) -> SubmitResponse:
        payload = {"measurements": [result.model_dump(mode="json") for result in results]}
        return SubmitResponse.model_validate(
            await self._request("POST", "/measurements", json=payload)
        )
