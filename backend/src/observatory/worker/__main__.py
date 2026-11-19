"""Worker entry point: ``python -m observatory.worker [--once]``."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import signal

from observatory.config import Settings, get_settings
from observatory.logs import configure_logging
from observatory.services.probes import ProbeConfigurationError
from observatory.worker.context import worker_context
from observatory.worker.jobs import build_jobs, database_recorder, prepare
from observatory.worker.locking import keep_lock_alive, worker_singleton
from observatory.worker.scheduler import JobRunner, run_all_forever

logger = logging.getLogger("observatory.worker")


def _install_signal_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        # Not supported by the Windows event loop: Ctrl+C then raises KeyboardInterrupt.
        with contextlib.suppress(NotImplementedError, RuntimeError):
            loop.add_signal_handler(sig, stop.set)


async def run_worker(settings: Settings, *, once: bool) -> int:
    stop = asyncio.Event()
    _install_signal_handlers(stop)
    async with (
        worker_context(settings) as ctx,
        worker_singleton(ctx.engine, stop) as lock_connection,
    ):
        if lock_connection is None:
            return 0
        probe = await prepare(ctx)
        jobs = build_jobs(ctx, probe)
        runner = JobRunner(database_recorder(ctx.session_factory))
        logger.info("worker_started", extra={"jobs": len(jobs), "once": once})
        if once:
            results = [await runner.run_once(job) for job in jobs]
            failed = results.count(False)
            logger.info("worker_once_completed", extra={"jobs": len(jobs), "failed": failed})
            return 1 if failed else 0
        async with asyncio.TaskGroup() as group:
            group.create_task(run_all_forever(runner, jobs, stop))
            group.create_task(keep_lock_alive(lock_connection, stop))
    logger.info("worker_stopped")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Infrastructure Observatory worker")
    parser.add_argument("--once", action="store_true", help="run every job once and exit")
    args = parser.parse_args()
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    try:
        raise SystemExit(asyncio.run(run_worker(settings, once=args.once)))
    except ProbeConfigurationError as exc:
        logger.error("probe_configuration_error", extra={"error": str(exc)})
        raise SystemExit(2) from exc
    except KeyboardInterrupt:
        logger.info("worker_interrupted")


if __name__ == "__main__":
    main()
