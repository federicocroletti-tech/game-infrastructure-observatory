from __future__ import annotations

from pydantic import Field, SecretStr

from observatory.config import ProbeSettings


class AgentSettings(ProbeSettings):
    agent_api_url: str = Field(pattern=r"^https?://")
    agent_token: SecretStr
    agent_checks_refresh_seconds: int = Field(900, ge=60, le=86_400)
    agent_flush_interval_seconds: int = Field(15, ge=1, le=300)
    agent_batch_size: int = Field(100, ge=1, le=500)
    agent_buffer_limit: int = Field(5000, ge=100, le=100_000)
