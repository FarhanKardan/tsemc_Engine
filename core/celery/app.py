import os
from celery import Celery
from kombu import Queue
from celery.signals import after_setup_logger, after_setup_task_logger
from core.custom_logger import setup_logging, MyJSONFormatter

_CELERY_JSON_FMT_KEYS = {
    "level": "levelname",
    "message": "message",
    "timestamp": "timestamp",
    "logger": "name",
    "module": "module",
    "function": "funcName",
    "line": "lineno",
    "thread_name": "threadName",
}


def configure_celery_logging(**kwargs):
    """Configure Celery loggers to use our JSON file handler and formatter."""
    setup_logging()

    task_logger = kwargs.get("logger", None)
    if task_logger:
        for handler in task_logger.handlers[:]:
            task_logger.removeHandler(handler)

        from logging import getHandlerByName

        file_json = getHandlerByName("file_json")
        if file_json:
            task_logger.addHandler(file_json)

        json_formatter = MyJSONFormatter(fmt_keys=_CELERY_JSON_FMT_KEYS)
        for handler in task_logger.handlers:
            handler.setFormatter(json_formatter)

# Create Celery Instance
celery_app = Celery("tsetmc_worker")

# Configuration
celery_app.conf.broker_url = os.getenv("REDIS_URL")
celery_app.conf.result_backend = os.getenv("CELERY_RESULT_BACKEND")
celery_app.conf.result_expires = 60
celery_app.conf.timezone = 'Asia/Tehran'
celery_app.conf.enable_utc = False
celery_app.conf.worker_hijack_root_logger = False

celery_app.conf.task_queues = (
    Queue("arb"),
    Queue("pipeline"),
    Queue("queue"),
)
celery_app.conf.task_routes = {
    "tasks.scan_arbitrage": {"queue": "arb"},
    "tasks.update_overview": {"queue": "pipeline"},
    "tasks.update_orderbook": {"queue": "pipeline"},
    "tasks.process_queue": {"queue": "queue"},
}

# Connect signals
after_setup_logger.connect(configure_celery_logging)
after_setup_task_logger.connect(configure_celery_logging)

