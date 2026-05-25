import asyncio

from core.app_config_store import get_effective_app_config
from core.celery.app import celery_app
from core.custom_logger import get_logger
from core.interval_config_snapshot import (
    build_celery_beat_schedule,
    is_scan_arbitrage_enabled,
)
from core.market_hours import should_run_celery_task
from models.enums.queue_type import QueueTypeENUM
from services.arbitrage_scanner_service import ArbitrageScannerService
from services.tsetmc_service import TsetmcService

logger = get_logger()

# Initialize Service
tsetmc_service = TsetmcService(singleton=True)


def _load_app_config():
    return get_effective_app_config(redact_secrets=False)


async def _run_tsetmc_async(coro):
    """Run coroutine and close aiohttp sessions before the event loop shuts down."""
    try:
        return await coro
    finally:
        await tsetmc_service.client.close()


def _run_tsetmc(coro):
    return asyncio.run(_run_tsetmc_async(coro))


@celery_app.task(name="tasks.update_overview")
def update_overview_task():
    """
    Fetch latest overview and process queue.
    """
    app_config = _load_app_config()
    if should_run_celery_task("update_overview", app_config):
        _run_tsetmc(tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW))


@celery_app.task(name="tasks.update_orderbook")
def update_orderbook_task():
    """
    Fetch orderbook for a given instrument and type.
    """
    app_config = _load_app_config()
    if should_run_celery_task("update_orderbook", app_config):
        _run_tsetmc(tsetmc_service.check_for_orderbook_updates())
        _run_tsetmc(tsetmc_service.check_for_underlying_updates())


@celery_app.task(name="tasks.process_queue")
def process_queue_task():
    app_config = _load_app_config()
    if should_run_celery_task("process_queue", app_config):
        _run_tsetmc(tsetmc_service.process_queue())


@celery_app.task(name="tasks.scan_arbitrage")
def scan_arbitrage_task():
    """
    Scan for arbitrage opportunities and dispatch via arb opportunity sink.
    """
    if not is_scan_arbitrage_enabled():
        return

    app_config = _load_app_config()
    if should_run_celery_task("scan_arbitrage", app_config):
        scanner = ArbitrageScannerService()
        _run_tsetmc(scanner.scan())


celery_app.conf.beat_schedule = build_celery_beat_schedule()
