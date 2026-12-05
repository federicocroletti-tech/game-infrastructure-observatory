"""FastAPI dependencies: database session, settings, authentication, common parameters."""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from observatory.api.errors import ApiError
from observatory.config import Settings
from observatory.db.models import Probe
from observatory.db.session import create_engine, create_session_factory
from observatory.services.probes import authenticate_probe
from observatory.timeutils import utcnow

PLATFORM_ID = r"^[a-z0-9-]{1,32}$"


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def session_factory_of(app: FastAPI) -> async_sessionmaker[AsyncSession]:
    """Session factory created by the lifespan, or lazily where lifespan events do not run."""
    factory: async_sessionmaker[AsyncSession] | None = getattr(app.state, "session_factory", None)
    if factory is None:
        engine = create_engine(app.state.settings, application_name="observatory-api")
        app.state.engine = engine
        factory = app.state.session_factory = create_session_factory(engine)
    return factory


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with session_factory_of(request.app)() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@dataclass(frozen=True, slots=True)
class Pagination:
    limit: int
    offset: int


def pagination(
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> Pagination:
    return Pagination(limit, offset)


PaginationDep = Annotated[Pagination, Depends(pagination)]


@dataclass(frozen=True, slots=True)
class TimeRange:
    start: datetime
    end: datetime


def time_range(
    start: Annotated[
        AwareDatetime | None,
        Query(alias="from", description="Inclusive start (ISO-8601 with timezone)"),
    ] = None,
    end: Annotated[
        AwareDatetime | None,
        Query(alias="to", description="Exclusive end (ISO-8601 with timezone)"),
    ] = None,
) -> TimeRange:
    resolved_end = end or utcnow()
    resolved_start = start or resolved_end - timedelta(hours=24)
    if resolved_start >= resolved_end:
        raise ApiError(422, "invalid_time_range", "'from' must be earlier than 'to'")
    return TimeRange(resolved_start, resolved_end)


TimeRangeDep = Annotated[TimeRange, Depends(time_range)]


def _bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, value = authorization.partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


async def require_admin(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if not settings.admin_api_enabled or settings.admin_api_token is None:
        raise ApiError(403, "admin_api_disabled", "set ADMIN_API_TOKEN to enable the admin API")
    token = _bearer(authorization)
    expected = settings.admin_api_token.get_secret_value()
    if token is None or not hmac.compare_digest(token.encode(), expected.encode()):
        raise ApiError(
            401,
            "invalid_admin_token",
            "a valid admin bearer token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_collect_token(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if settings.collect_token is None or not settings.collect_token.get_secret_value():
        raise ApiError(403, "collect_disabled", "set COLLECT_TOKEN to enable remote collection")
    token = _bearer(authorization)
    expected = settings.collect_token.get_secret_value()
    if token is None or not hmac.compare_digest(token.encode(), expected.encode()):
        raise ApiError(
            401,
            "invalid_collect_token",
            "a valid collect bearer token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_probe(
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Probe:
    token = _bearer(authorization)
    probe = await authenticate_probe(session, token) if token else None
    if probe is None:
        raise ApiError(
            401,
            "invalid_probe_token",
            "a valid probe bearer token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return probe


ProbeDep = Annotated[Probe, Depends(require_probe)]
AdminDep = Depends(require_admin)
