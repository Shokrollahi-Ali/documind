import json
import logging
from collections.abc import Iterator

import pytest

from documind.core.logging_config import configure_api_logging, configure_logging

UVICORN_LOGGER_NAMES = ("uvicorn", "uvicorn.error", "uvicorn.access")


def save_logger_state(logger: logging.Logger) -> tuple[list[logging.Handler], int, bool]:
    return list(logger.handlers), logger.level, logger.propagate


def restore_logger_state(
    logger: logging.Logger,
    state: tuple[list[logging.Handler], int, bool],
) -> None:
    handlers, level, propagate = state
    logger.handlers = handlers
    logger.setLevel(level)
    logger.propagate = propagate


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    loggers = [logging.getLogger(), *(logging.getLogger(name) for name in UVICORN_LOGGER_NAMES)]
    saved_states = [save_logger_state(logger) for logger in loggers]

    yield

    for logger, state in zip(loggers, saved_states, strict=True):
        restore_logger_state(logger, state)


def read_log_lines(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    output = capsys.readouterr().out
    return [json.loads(line) for line in output.splitlines()]


def test_logs_are_written_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    logging.getLogger("documind.test").info("Dispatched %s documents", 3)

    [log_line] = read_log_lines(capsys)
    assert log_line["level"] == "INFO"
    assert log_line["logger"] == "documind.test"
    assert log_line["message"] == "Dispatched 3 documents"
    assert isinstance(log_line["time"], str)


def test_errors_include_the_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    try:
        raise ValueError("Invalid document")
    except ValueError:
        logging.getLogger("documind.test").exception("Processing failed")

    [log_line] = read_log_lines(capsys)
    assert log_line["level"] == "ERROR"
    assert "ValueError: Invalid document" in str(log_line["exc_info"])


def test_messages_below_the_log_level_are_skipped(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")

    logging.getLogger("documind.test").info("Hidden")
    logging.getLogger("documind.test").warning("Visible")

    assert [log_line["message"] for log_line in read_log_lines(capsys)] == ["Visible"]


def test_uvicorn_logs_use_the_json_format(capsys: pytest.CaptureFixture[str]) -> None:
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.addHandler(logging.StreamHandler())
    access_logger.propagate = False

    configure_api_logging("INFO")
    access_logger.info(
        '%s - "%s %s HTTP/%s" %d',
        "127.0.0.1:5000",
        "GET",
        "/health",
        "1.1",
        200,
        extra={"color_message": "colored text"},
    )

    [log_line] = read_log_lines(capsys)
    assert log_line["logger"] == "uvicorn.access"
    assert log_line["message"] == '127.0.0.1:5000 - "GET /health HTTP/1.1" 200'
    assert "color_message" not in log_line
