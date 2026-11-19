from __future__ import annotations

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from observatory.db.models import Base, MonitoringRegion
from tests.conftest import alembic_config

pytestmark = pytest.mark.db


@pytest.mark.anyio
async def test_schema_matches_models(engine: AsyncEngine) -> None:
    def diff(connection: Connection) -> list[object]:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return list(compare_metadata(context, Base.metadata))

    async with engine.connect() as connection:
        assert await connection.run_sync(diff) == []


@pytest.mark.anyio
async def test_regions_are_seeded(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                select(MonitoringRegion.id).order_by(MonitoringRegion.sort_order)
            )
        ).scalars()
        assert list(rows) == ["europe", "north-america", "asia", "south-america"]


@pytest.mark.anyio
async def test_time_series_indexes_exist(engine: AsyncEngine) -> None:
    def indexes(connection: Connection) -> set[str]:
        return {index["name"] for index in inspect(connection).get_indexes("metric_measurements")}

    async with engine.connect() as connection:
        names = await connection.run_sync(indexes)
        assert {"ix_metric_measurements_check_time", "ix_metric_measurements_time_brin"} <= names
        timestamp_types = (
            await connection.execute(
                text(
                    "SELECT DISTINCT data_type FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND data_type LIKE 'timestamp%'"
                )
            )
        ).scalars()
        assert set(timestamp_types) == {"timestamp with time zone"}


def test_downgrade_and_upgrade_round_trip(migrated_database: str) -> None:
    config = alembic_config(migrated_database)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
