# custom_logger.py
import datetime as dt
import json
import logging
import logging.config
import atexit
import pathlib
import os
from typing_extensions import override
from zoneinfo import ZoneInfo
import datetime as dt

TEHRAN_TZ = ZoneInfo("Asia/Tehran")

# Built-in LogRecord attributes to ignore when including extras
LOG_RECORD_BUILTIN_ATTRS = {
    "args", "asctime", "created", "exc_info", "exc_text", "filename",
    "funcName", "levelname", "levelno", "lineno", "module", "msecs",
    "message", "msg", "name", "pathname", "process", "processName",
    "relativeCreated", "stack_info", "thread", "threadName", "taskName",
}

# -------------------------------
# Custom JSON Formatter
# -------------------------------
class MyJSONFormatter(logging.Formatter):
    def __init__(self, *, fmt_keys: dict[str, str] | None = None):
        super().__init__()
        self.fmt_keys = fmt_keys if fmt_keys is not None else {}

    @override
    def format(self, record: logging.LogRecord) -> str:
        message = self._prepare_log_dict(record)
        return json.dumps(message, default=str)

    def _prepare_log_dict(self, record: logging.LogRecord):
        always_fields = {
        "message": record.getMessage(),
        "timestamp": dt.datetime.fromtimestamp(record.created, tz=TEHRAN_TZ).isoformat(timespec="seconds"),
    }

        if record.exc_info is not None:
            always_fields["exc_info"] = self.formatException(record.exc_info)
        if record.stack_info is not None:
            always_fields["stack_info"] = self.formatStack(record.stack_info)

        message = {
            key: msg_val if (msg_val := always_fields.pop(val, None)) is not None
            else getattr(record, val)
            for key, val in self.fmt_keys.items()
        }
        message.update(always_fields)

        # Include any extra attributes
        for key, val in record.__dict__.items():
            if key not in LOG_RECORD_BUILTIN_ATTRS:
                message[key] = val

        return message

# -------------------------------
# Optional filter example
# -------------------------------
class NonErrorFilter(logging.Filter):
    """Allow logs with level < ERROR (DEBUG, INFO, WARNING)"""
    @override
    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno < logging.ERROR

# -------------------------------
# Setup logging function
# -------------------------------
def setup_logging(auto_setup: bool = False):
    """
    Call this early in your program (main entrypoint)
    before importing modules that use logging.
    """
    debug_env = os.getenv("DEBUG", "False").lower() in ("1", "true", "yes")
    config_file = pathlib.Path(
        "configs/logging_config.json" if debug_env else "configs/logging_config_prod.json"
    )

    if not config_file.exists():
        raise FileNotFoundError(f"Logging config file not found: {config_file}")

    with open(config_file) as f:
        config = json.load(f)

    if not debug_env:
        _apply_celery_log_basename(config)

    logging.config.dictConfig(config)


def _apply_celery_log_basename(config: dict) -> None:
    """Set per-worker Celery log file from CELERY_LOG_BASENAME (prod compose)."""
    basename = os.getenv("CELERY_LOG_BASENAME", "celery_worker")
    handlers = config.get("handlers") or {}
    file_json = handlers.get("file_json")
    if isinstance(file_json, dict):
        file_json["filename"] = f"logs/{basename}.log.jsonl"

    # If you use a QueueHandler + QueueListener in your config:
    # listener = getattr(logging.getLogger(), "listener", None)
    # if listener:
    #     listener.start()
    #     atexit.register(listener.stop)

# -------------------------------
# Get logger safely
# -------------------------------
def get_logger(name: str | None = None) -> logging.Logger:
    """
    Returns a logger named <LOGGER_NAME>_<environment>.
    Use __name__ in modules that import this.
    """
    logger_name = name or os.getenv("LOGGER_NAME", "flights_node")
    env = "release" if os.getenv("DEBUG", "False") == "False" else "development"
    return logging.getLogger(f"{logger_name}_{env}")
