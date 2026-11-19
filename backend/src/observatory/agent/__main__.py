"""Agent entry point: ``python -m observatory.agent``."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import signal
from functools import partial

import httpx

from observatory.agent.buffer import MeasurementBuffer
from observatory.agent.client import CentralApiClient, CentralApiError
from observatory.agent.config import AgentSettings
from observatory.catalog.schema import CheckSpec
from observatory.http.client import HostRateLimiter, create_async_client
from observatory.logs import configure_logging
from observatory.monitoring.runner import SyntheticRunner
from observatory.worker.scheduler import (
    JobRunner,
    JobSpec,
    run_all_forever,
    spread_delays,
    wait_or_stop,
)

logger = logging.getLogger("observatory.agent")


async def run_check(runner: SyntheticRunner, buffer: MeasurementBuffer, spec: CheckSpec) -> None:
    buffer.add(await runner.run(spec))


async def flush(api: CentralApiClient, buffer: MeasurementBuffer, batch_size: int) -> None:
    while len(buffer):
        batch = buffer.take(batch_size)
        try:
            response = await api.submit(batch)
        except CentralApiError as exc:
            if exc.is_permanent:
                logger.error("agent_batch_refused", extra={"size": len(batch), "error": str(exc)})
                continue
            buffer.restore(batch)
            raise
        if response.rejected:
            logger.warning(
                "agent_measurements_rejected",
                extra={"rejected": len(response.rejected), "first": response.rejected[0]},
            )


def check_jobs(
    specs: list[CheckSpec],
    runner: SyntheticRunner,
    buffer: MeasurementBuffer,
    interval_floor: int,
) -> list[JobSpec]:
    return [
        JobSpec(
            name=f"synthetic:{spec.id}",
            interval_seconds=max(spec.interval_seconds, interval_floor),
            run=partial(run_check, runner, buffer, spec),
            initial_delay_seconds=delay,
            timeout_seconds=spec.timeout_seconds + 30,
        )
        for spec, delay in zip(specs, spread_delays(len(specs), interval_floor), strict=True)
    ]


async def run_agent(settings: AgentSettings, stop: asyncio.Event) -> None:
    async with (
        create_async_client(settings, keepalive=False) as synthetic_client,
        httpx.AsyncClient(
            timeout=30, headers={"User-Agent": settings.user_agent}
        ) as central_client,
    ):
        api = CentralApiClient(
            central_client, settings.agent_api_url, settings.agent_token.get_secret_value()
        )
        me = await api.whoami()
        logger.info("agent_authenticated", extra={"probe": me.id, "region": me.region_id})
        buffer = MeasurementBuffer(settings.agent_buffer_limit)
        runner = SyntheticRunner(
            synthetic_client,
            HostRateLimiter(settings.http_per_host_min_interval_seconds),
            max_body_bytes=settings.synthetic_max_body_bytes,
            retries=settings.synthetic_retries,
        )
        scheduler = JobRunner()
        flusher = JobSpec(
            name="flush",
            interval_seconds=settings.agent_flush_interval_seconds,
            run=partial(flush, api, buffer, settings.agent_batch_size),
            timeout_seconds=120,
        )
        async with asyncio.TaskGroup() as group:
            group.create_task(scheduler.run_forever(flusher, stop))
            while not stop.is_set():
                specs = await api.checks()
                logger.info("agent_catalog_loaded", extra={"checks": len(specs)})
                generation = asyncio.Event()
                jobs = check_jobs(specs, runner, buffer, settings.synthetic_interval_seconds)
                task = group.create_task(run_all_forever(scheduler, jobs, generation))
                while not await wait_or_stop(stop, settings.agent_checks_refresh_seconds):
                    try:
                        latest = await api.checks()
                    except CentralApiError as exc:
                        logger.warning("agent_catalog_refresh_failed", extra={"error": str(exc)})
                        continue
                    if latest != specs:
                        break
                generation.set()
                await task
        with contextlib.suppress(CentralApiError, TimeoutError):
            async with asyncio.timeout(20):
                await flush(api, buffer, settings.agent_batch_size)


def main() -> None:
    settings = AgentSettings()  # values come from the environment
    configure_logging(settings.log_level, settings.log_format)
    stop = asyncio.Event()

    async def runner() -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(NotImplementedError, RuntimeError):
                loop.add_signal_handler(sig, stop.set)
        await run_agent(settings, stop)

    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        logger.info("agent_interrupted")


if __name__ == "__main__":
    main()
