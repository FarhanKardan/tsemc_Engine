import json
import os
from celery import Celery
from celery.schedules import crontab
from celery.utils.log import get_task_logger  
from celery.signals import after_setup_logger, after_setup_task_logger  
from custom_logger import setup_logging ,get_logger
import asyncio
from configurations import init as init_config
from models.enums.orderbook_type import OrderBookENUM
from models.enums.queue_type import QueueTypeENUM
from models.queue_item import QueueItemDataModel
from datetime import timedelta
from services.tsetmc_service import TsetmcService,STOCK_NAME_KEY
from redis_client import get_value as get_redis_value , get_redis_client , init as redis_init
from time import time
from datetime import datetime

"""this file responsible for configuring celery , celery tasks and workers"""

# Set up custom logging at the very beginning
redis_init()
setup_logging()
logger = get_logger()  # Get logger instance properly



celery = Celery(__name__)
celery.conf.broker_url = os.getenv("REDIS_URL")
celery.conf.result_backend = os.getenv("CELERY_RESULT_BACKEND")
celery.conf.result_expires = 60  # Results will expire after 60 seconds
celery.conf.timezone = 'Asia/Tehran'  # or your actual timezone
celery.conf.enable_utc = False

# Disable Celery's root logger hijacking to respect your custom config
celery.conf.worker_hijack_root_logger = False


# Global variable to track initialization
is_init = False

# Function to apply your logging config (reuse your setup_logging)
def configure_celery_logging(**kwargs):
    # Re-apply your config to the root logger and handlers
    redis_init()
    setup_logging()
    logger=get_logger()
    # Optionally, add a custom formatter to the celery.task logger for task metadata
    task_logger = kwargs.get('logger', None)
    if task_logger:
        # Clear existing handlers if needed and add yours
        for handler in task_logger.handlers[:]:
            task_logger.removeHandler(handler)
        # Add your queue_handler or other handlers here if not propagated from root
        from logging import getLogger, getHandlerByName
        queue_handler = getHandlerByName("queue_handler")
        if queue_handler:
            task_logger.addHandler(queue_handler)
        # Use your JSON formatter (it already handles custom fields)
        from custom_logger import MyJSONFormatter
        json_formatter = MyJSONFormatter(fmt_keys={
            "level": "levelname",
            "message": "message",
            "timestamp": "timestamp",
            "logger": "name",
            "module": "module",
            "function": "funcName",
            "line": "lineno",
            "thread_name": "threadName"
        })
        for handler in task_logger.handlers:
            handler.setFormatter(json_formatter)

# Connect to signals: Apply config after Celery sets up its loggers
after_setup_logger.connect(configure_celery_logging)
after_setup_task_logger.connect(configure_celery_logging)


# --- Beat schedule: multiple periodic entries ---
celery.conf.beat_schedule = {
    # run a single task every 30 seconds
    "update_overview": {
        "task": "tasks.update_overview",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_OVERVIEW_TASK_INTERVAL",60))),
        "args": ("heartbeat",),
    },
    "update_orderbook": {
        "task": "tasks.update_orderbook",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_ORDERBOOK_TASK_INTERVAL",30))),
        "args": ("heartbeat",),
    },
    "process_queue": {
        "task": "tasks.process_queue",
        "schedule": timedelta(seconds=int(os.getenv("PROCESS_QUEUE_TASK_INTERVAL",30))),
        "args": ("heartbeat",),
    },
    

    # run a chain (triggering a series) every minute
    # "chain-every-minute": {
    #     "task": "app.tasks.trigger_chain",  # this task launches the chain
    #     "schedule": crontab(minute="*/1"),
    #     "args": (),
    # },

    # # run a task at 3:00 AM every day
    # "daily-report": {
    #     "task": "app.tasks.generate_daily_report",
    #     "schedule": crontab(hour=3, minute=0),
    #     "args": (),
    # },
}


#its better to implement with crontab I think
def is_within_schedule():
    now = datetime.now()
    weekday = now.weekday()  # 0=Mon, ..., 4=Fri, 5=Sat, 6=Sun
    time_ok = 9 <= now.hour <= 13  # 8 AM to 1 PM inclusive
    if now.hour == 13:
        time_ok = (now.minute == 0 and now.second == 0)  # only exactly 13:00:00
    
    day_ok = weekday != 4  # exclude Friday
    day_ok = weekday != 3  # exclude Friday
    
    return day_ok and time_ok

tsetmc_service = TsetmcService(singleton=True)

@celery.task(name="tasks.update_overview")
def update_overview_task(*args, **kwargs):
    """
    Fetch latest overview and process queue.
    """

    if is_within_schedule():
        asyncio.run(tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW))
    


@celery.task(name="tasks.update_orderbook")
def update_orderbook_task(*args, **kwargs):
    """
    Fetch orderbook for a given instrument and type.
    """
    if is_within_schedule():
        asyncio.run(tsetmc_service.check_for_orderbook_updates())



@celery.task(name="tasks.process_queue")
def process_queue(*args, **kwargs):
    if is_within_schedule():
        asyncio.run(tsetmc_service.process_queue())

