"""Application configuration loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from observatory import __version__

DEFAULT_CATALOG_PATH = Path(__file__).parent / "catalog" / "default.toml"
DEFAULT_USER_AGENT = (
    f"GameInfrastructureObservatory/{__version__} "
    "(+https://github.com/federicocroletti-tech/game-infrastructure-observatory)"
)


class ProbeSettings(BaseSettings):
    """Settings shared by every process that performs outbound requests (worker and agent)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    catalog_path: Path = DEFAULT_CATALOG_PATH
    user_agent: str = DEFAULT_USER_AGENT

    synthetic_interval_seconds: int = Field(60, ge=30, le=3600)
    synthetic_timeout_seconds: float = Field(10.0, gt=0, le=60)
    synthetic_max_body_bytes: int = Field(262_144, ge=1024, le=5_000_000)
    synthetic_concurrency: int = Field(4, ge=1, le=32)
    synthetic_retries: int = Field(0, ge=0, le=3)

    http_max_retries: int = Field(3, ge=0, le=6)
    http_backoff_base_seconds: float = Field(1.0, gt=0, le=30)
    http_backoff_max_seconds: float = Field(30.0, gt=0, le=300)
    http_per_host_min_interval_seconds: float = Field(2.0, ge=0, le=60)
    # "certifi": Mozilla CA bundle (reproducible). "system": OS trust store, needed behind
    # sanctioned TLS inspection; measurements then include the proxy path.
    http_tls_trust_store: Literal["certifi", "system"] = "certifi"
    http_ca_bundle: Path | None = None


class Settings(ProbeSettings):
    """Settings for the API and the worker (both need the database)."""

    database_url: SecretStr
    db_pool_size: int = Field(5, ge=1, le=50)
    db_max_overflow: int = Field(5, ge=0, le=50)
    db_echo: bool = False

    cors_allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:4200"]
    api_rate_limit_per_minute: int = Field(300, ge=0)
    admin_api_token: SecretStr | None = None
    # Enables POST /api/v1/internal/collect (one synthetic cycle, for serverless hosting).
    collect_token: SecretStr | None = None
    collect_min_interval_seconds: int = Field(60, ge=30, le=3600)
    # Built Angular app (``.../browser``) served by the API itself, e.g. on Vercel.
    frontend_dist_dir: Path | None = None
    # Client IPs are personal data (GDPR): access logs omit them unless explicitly enabled.
    log_client_ip: bool = False

    embedded_probe_enabled: bool = True
    probe_id: str = Field("local-1", pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    probe_name: str = "Local embedded probe"
    probe_region: str | None = None

    synthetic_degraded_latency_ms: float = Field(3000.0, gt=0)
    synthetic_stale_after_seconds: int = Field(300, ge=60)

    official_poll_interval_seconds: int = Field(120, ge=30, le=3600)
    official_timeout_seconds: float = Field(10.0, gt=0, le=60)
    official_stale_after_seconds: int = Field(600, ge=60)

    analysis_interval_seconds: int = Field(60, ge=15)
    analysis_window_minutes: int = Field(15, ge=5, le=180)
    analysis_baseline_hours: int = Field(24, ge=1, le=168)
    analysis_min_samples: int = Field(3, ge=1, le=100)
    analysis_error_rate_threshold: float = Field(0.2, gt=0, le=1)
    analysis_latency_factor: float = Field(2.0, gt=1, le=10)
    detected_incident_min_minutes: int = Field(3, ge=1, le=60)

    rollup_interval_seconds: int = Field(300, ge=60)
    retention_interval_seconds: int = Field(3600, ge=300)
    raw_retention_days: int = Field(14, ge=1, le=90)
    rollup_retention_days: int = Field(365, ge=7, le=3650)
    analysis_retention_days: int = Field(90, ge=1)
    source_poll_retention_days: int = Field(14, ge=1)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def admin_api_enabled(self) -> bool:
        return self.admin_api_token is not None and bool(self.admin_api_token.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
