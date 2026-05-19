import os
from datetime import datetime, timedelta
import asyncio
from core.celery.app import celery_app
from services.tsetmc_service import TsetmcService
from services.arbitrage_scanner_service import ArbitrageScannerService

from models.enums.queue_type import QueueTypeENUM
from core.custom_logger import get_logger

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
        time_ok = (now.minute == 0 and now.second == 0)  # only exactly 13:00:00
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
    Scan for arbitrage opportunities and POST them to the core_backend reader webhook.
    """
    #remove
    return

    if is_within_schedule():
        # Create the service instance
        scanner = ArbitrageScannerService()
        asyncio.run(scanner.scan())


# Beat Schedule Definition
celery_app.conf.beat_schedule = {
    "update_overview": {
        "task": "tasks.update_overview",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_OVERVIEW_TASK_INTERVAL", 60))),
        "args": (),
    },
    "update_orderbook": {
        "task": "tasks.update_orderbook",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_ORDERBOOK_TASK_INTERVAL", 30))),
        "args": (),
    },
    "process_queue": {
        "task": "tasks.process_queue",
        "schedule": timedelta(seconds=int(os.getenv("PROCESS_QUEUE_TASK_INTERVAL", 30))),
        "args": (),
    },
    "scan_arbitrage": {
        "task": "tasks.scan_arbitrage",
        "schedule": timedelta(seconds=int(os.getenv("SCAN_ARBITRAGE_TASK_INTERVAL", 20))),
        "args": (),
    },
}
