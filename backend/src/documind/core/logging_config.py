import logging
import sys

from pythonjsonlogger.core import RESERVED_ATTRS
from pythonjsonlogger.json import JsonFormatter

EXCLUDED_LOG_FIELDS = [*RESERVED_ATTRS, "color_message"]


def create_json_formatter() -> JsonFormatter:
    return JsonFormatter(
        "{levelname}{name}{message}",
        style="{",
        timestamp="time",
        rename_fields={"levelname": "level", "name": "logger"},
        reserved_attrs=EXCLUDED_LOG_FIELDS,
    )


def configure_logging(log_level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(create_json_formatter())
    logging.basicConfig(level=log_level, handlers=[handler], force=True)


def send_uvicorn_logs_to_root_logger() -> None:
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True


def configure_api_logging(log_level: str) -> None:
    configure_logging(log_level)
    send_uvicorn_logs_to_root_logger()
