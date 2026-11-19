"""Synthetic check catalog: TOML file validated with Pydantic at startup."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from observatory.domain.enums import ComponentCategory
from observatory.domain.i18n import LocalizedText

CHECK_ID_PATTERN = r"^[a-z0-9][a-z0-9.-]{2,95}$"


class CheckAssertions(BaseModel):
    """Optional content assertions. Keep them minimal: they must not depend on page layout."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    body_contains: str | None = Field(None, min_length=1, max_length=256)
    json_keys: tuple[str, ...] = ()


class CheckDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interval_seconds: int = Field(60, ge=30, le=3600)
    timeout_seconds: float = Field(10.0, gt=0, le=60)
    method: Literal["GET", "HEAD"] = "GET"
    expected_statuses: tuple[int, ...] = (200,)
    follow_redirects: bool = True


class CheckDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=CHECK_ID_PATTERN)
    platform: str
    category: ComponentCategory
    name: LocalizedText
    url: str = Field(max_length=1024)
    verifies: LocalizedText
    limitations: list[LocalizedText] = []
    enabled: bool = True
    assertions: CheckAssertions = CheckAssertions()
    interval_seconds: int | None = Field(None, ge=30, le=3600)
    timeout_seconds: float | None = Field(None, gt=0, le=60)
    method: Literal["GET", "HEAD"] | None = None
    expected_statuses: tuple[int, ...] | None = None
    follow_redirects: bool | None = None

    @field_validator("url")
    @classmethod
    def _https_only(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("synthetic checks must use https:// URLs")
        return value

    @model_validator(mode="after")
    def _id_matches_platform(self) -> Self:
        if not self.id.startswith(f"{self.platform}."):
            raise ValueError(f"check id {self.id!r} must start with '{self.platform}.'")
        return self


class CheckSpec(BaseModel):
    """Fully resolved check, as executed by a probe (embedded or remote)."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(pattern=CHECK_ID_PATTERN)
    platform_id: str
    category: ComponentCategory
    url: str
    method: Literal["GET", "HEAD"]
    expected_statuses: tuple[int, ...]
    follow_redirects: bool
    timeout_seconds: float
    interval_seconds: int
    assertions: CheckAssertions


class Catalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    defaults: CheckDefaults = CheckDefaults()
    checks: list[CheckDefinition]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen: set[str] = set()
        for check in self.checks:
            if check.id in seen:
                raise ValueError(f"duplicate check id {check.id!r}")
            seen.add(check.id)
        return self

    def resolve(self, check: CheckDefinition) -> CheckSpec:
        defaults = self.defaults
        return CheckSpec(
            id=check.id,
            platform_id=check.platform,
            category=check.category,
            url=check.url,
            method=check.method or defaults.method,
            expected_statuses=check.expected_statuses or defaults.expected_statuses,
            follow_redirects=(
                defaults.follow_redirects
                if check.follow_redirects is None
                else check.follow_redirects
            ),
            timeout_seconds=check.timeout_seconds or defaults.timeout_seconds,
            interval_seconds=check.interval_seconds or defaults.interval_seconds,
            assertions=check.assertions,
        )

    def enabled_specs(self) -> list[CheckSpec]:
        return [self.resolve(check) for check in self.checks if check.enabled]


def load_catalog(path: Path, known_platforms: set[str] | None = None) -> Catalog:
    with path.open("rb") as handle:
        catalog = Catalog.model_validate(tomllib.load(handle))
    if known_platforms is not None:
        unknown = {check.platform for check in catalog.checks} - known_platforms
        if unknown:
            raise ValueError(f"catalog references unknown platforms: {sorted(unknown)}")
    return catalog
