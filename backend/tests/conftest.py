"""Shared fixtures.

Database tests need ``TEST_DATABASE_URL`` (a disposable PostgreSQL database): the schema is
rebuilt with Alembic once per session and every table is truncated before each test.
No test performs real network calls: external APIs are replaced by ``httpx.MockTransport``.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from observatory.db.models import Base
from observatory.db.session import create_session_factory, normalize_database_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REFERENCE_TABLES = {"monitoring_regions"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url
    config.attributes["skip_logging_config"] = True
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set: database tests skipped")
    return url


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    config = alembic_config(database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return database_url


@pytest.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(normalize_database_url(migrated_database), poolclass=NullPool)
    tables = ", ".join(
        f'"{table.name}"'
        for table in Base.metadata.sorted_tables
        if table.name not in REFERENCE_TABLES
    )
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)
