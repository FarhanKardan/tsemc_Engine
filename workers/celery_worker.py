import asyncio
from datetime import datetime

from core.celery.app import celery_app
from core.custom_logger import get_logger
from core.interval_config_snapshot import (
    build_celery_beat_schedule,
    is_scan_arbitrage_enabled,
)
from models.enums.queue_type import QueueTypeENUM
from services.arbitrage_scanner_service import ArbitrageScannerService
from services.tsetmc_service import TsetmcService

logger = get_logger()

# Initialize Service
tsetmc_service = TsetmcService(singleton=True)


def is_within_schedule():
    # BYPASS: Always return True to run tasks even when market is closed
    #remove
    return True

    # Original Schedule Logic (Commented Out)
    now = datetime.now()
    weekday = now.weekday()  # 0=Mon, ..., 4=Fri, 5=Sat, 6=Sun
    time_ok = 9 <= now.hour <= 13  # 8 AM to 1 PM inclusive
    if now.hour == 13:
        time_ok = now.minute == 0 and now.second == 0  # only exactly 13:00:00
    day_ok = weekday != 4 and weekday != 3  # exclude Friday and Thursday
    return day_ok and time_ok


@celery_app.task(name="tasks.update_overview")
def update_overview_task():
    """
    Fetch latest overview and process queue.
    """
    if is_within_schedule():
        asyncio.run(tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW))


@celery_app.task(name="tasks.update_orderbook")
def update_orderbook_task():
    """
    Fetch orderbook for a given instrument and type.
    """
    if is_within_schedule():
        asyncio.run(tsetmc_service.check_for_orderbook_updates())

        result = asyncio.run(tsetmc_service.check_for_underlying_updates())
        #logger.warning(f"[check_for_underlying_updates] check_for_orderbook_updates result: {result}")


@celery_app.task(name="tasks.process_queue")
def process_queue_task():
    if is_within_schedule():
        asyncio.run(tsetmc_service.process_queue())


@celery_app.task(name="tasks.scan_arbitrage")
def scan_arbitrage_task():
    """
    Scan for arbitrage opportunities and dispatch via arb opportunity sink.
    """
    if not is_scan_arbitrage_enabled():
        return

    if is_within_schedule():
        scanner = ArbitrageScannerService()
        asyncio.run(scanner.scan())


celery_app.conf.beat_schedule = build_celery_beat_schedule()
