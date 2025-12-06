import os
from celery import Celery
from celery.signals import after_setup_logger, after_setup_task_logger
from core.custom_logger import setup_logging, get_logger, MyJSONFormatter
from core.redis_client import init as redis_init

def configure_celery_logging(**kwargs):
    """
    Configures Celery logging to use our custom JSON formatter and logger.
    """
    # Re-apply config to root logger
    redis_init()
    setup_logging()
    
    task_logger = kwargs.get('logger', None)
    if task_logger:
        # Clear existing handlers
        for handler in task_logger.handlers[:]:
            task_logger.removeHandler(handler)
            
        # Add queue_handler if available
        from logging import getHandlerByName
        queue_handler = getHandlerByName("queue_handler")
        if queue_handler:
            task_logger.addHandler(queue_handler)
            
        # Set formatter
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

# Create Celery Instance
celery_app = Celery("tsetmc_worker")

# Configuration
celery_app.conf.broker_url = os.getenv("REDIS_URL")
celery_app.conf.result_backend = os.getenv("CELERY_RESULT_BACKEND")
celery_app.conf.result_expires = 60
celery_app.conf.timezone = 'Asia/Tehran'
celery_app.conf.enable_utc = False
celery_app.conf.worker_hijack_root_logger = False

# Connect signals
after_setup_logger.connect(configure_celery_logging)
after_setup_task_logger.connect(configure_celery_logging)

