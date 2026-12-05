"""FastAPI application factory: ``uvicorn observatory.api.app:create_app --factory``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncEngine

from observatory import __version__
from observatory.api.errors import install_exception_handlers
from observatory.api.middleware import RateLimitMiddleware, RequestContextMiddleware
from observatory.api.routes import collect, incidents, metrics, operations, platforms, probes
from observatory.config import Settings, get_settings
from observatory.db.session import create_engine, create_session_factory
from observatory.logs import configure_logging
from observatory.schemas.common import ErrorResponse

DESCRIPTION = """
Observability API for the online infrastructure of PlayStation Network, Xbox network, Steam
and Epic Games.

* **Official** data comes only from documented public sources (today: Epic Games Statuspage).
* **Observed** data comes from synthetic checks run by probes; each sample carries its probe
  and region, assigned server-side.
* Every status carries its **freshness** (`live`, `stale`, `unavailable`): stale data is never
  presented as live, and missing coverage is reported as `unknown`.
"""

TAGS = [
    {"name": "platforms", "description": "Current status of platforms, categories, components"},
    {"name": "incidents", "description": "Official incidents and synthetic detections"},
    {"name": "metrics", "description": "Latency, availability and error time series"},
    {"name": "regions", "description": "Monitoring regions and probe coverage"},
    {"name": "analysis", "description": "Findings of the correlation engine"},
    {"name": "health", "description": "Health of the observatory itself"},
    {"name": "probes", "description": "Ingestion endpoints for remote probes (probe token)"},
    {"name": "admin", "description": "Probe administration (admin token)"},
    {"name": "internal", "description": "Scheduler-triggered collection cycle (collect token)"},
]


def create_app(
    settings: Settings | None = None,
    *,
    engine: AsyncEngine | None = None,
    configure_logs: bool = True,
) -> FastAPI:
    """Build the application. An externally owned ``engine`` (tests, embedding) is not disposed."""
    settings = settings or get_settings()
    if configure_logs:
        configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = engine is None
        active = engine or create_engine(settings, application_name="observatory-api")
        app.state.engine = active
        app.state.session_factory = create_session_factory(active)
        try:
            yield
        finally:
            if owned:
                await active.dispose()

    app = FastAPI(
        title="Game Infrastructure Observatory API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        responses={
            422: {"model": ErrorResponse, "description": "Validation error"},
            429: {"model": ErrorResponse, "description": "Rate limited"},
            503: {"model": ErrorResponse, "description": "Database unavailable"},
        },
    )
    app.state.settings = settings
    install_exception_handlers(app)

    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(platforms.router)
    v1.include_router(incidents.router)
    v1.include_router(metrics.router)
    v1.include_router(operations.regions_router)
    v1.include_router(operations.analysis_router)
    v1.include_router(operations.health_router)
    v1.include_router(probes.probes_router)
    v1.include_router(probes.admin_router)
    v1.include_router(collect.router)
    app.include_router(v1)
    if settings.frontend_dist_dir is not None:
        # API routes keep priority; unknown navigation paths fall back to the SPA index.
        app.frontend("/", directory=settings.frontend_dist_dir, fallback="index.html")

    # Added last = outermost. CORS wraps the limiter so 429 responses stay readable by browsers.
    app.add_middleware(
        RateLimitMiddleware,
        limit_per_minute=settings.api_rate_limit_per_minute,
        exempt_prefixes=("/api/v1/health",),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware, log_client_ip=settings.log_client_ip)
    return app
