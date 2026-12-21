import logging
import sys

from asgi_correlation_id import CorrelationIdFilter
from pythonjsonlogger.core import RESERVED_ATTRS
from pythonjsonlogger.json import JsonFormatter

EXCLUDED_LOG_FIELDS = [*RESERVED_ATTRS, "color_message"]


def create_json_formatter() -> JsonFormatter:
    return JsonFormatter(
        "{levelname}{name}{message}",
        style="{",
        timestamp="time",
        rename_fields={"levelname": "level", "name": "logger", "correlation_id": "request_id"},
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


def add_request_id_to_logs() -> None:
    for handler in logging.getLogger().handlers:
        handler.addFilter(CorrelationIdFilter())


def configure_api_logging(log_level: str) -> None:
    configure_logging(log_level)
    send_uvicorn_logs_to_root_logger()
    add_request_id_to_logs()
