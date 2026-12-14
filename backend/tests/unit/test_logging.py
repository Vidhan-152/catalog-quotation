
import io
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

import app.core.logging as app_logging
from app.core.config import Settings
from app.core.logging import (
    DevelopmentFormatter,
    JSONFormatter,
    RequestIdFilter,
    request_id_var,
    setup_logging,
)


@pytest.fixture
def log_record():
    return logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Test log message",
        args=(),
        exc_info=None,
    )


@pytest.fixture
def logging_state():
    """Snapshot and restore global logging configuration."""

    root_logger = logging.getLogger()

    logger_names = (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "pdfminer",
        "httpx",
        "chromadb",
        "sqlalchemy.engine",
        "sqlalchemy.pool",
    )

    original_root_handlers = root_logger.handlers[:]
    original_root_level = root_logger.level
    original_app_handler = app_logging._app_handler

    original_logger_states = {}

    for name in logger_names:
        logger = logging.getLogger(name)

        original_logger_states[name] = {
            "level": logger.level,
            "handlers": logger.handlers[:],
            "propagate": logger.propagate,
        }

    if original_app_handler is not None:
        root_logger.removeHandler(original_app_handler)
        app_logging._app_handler = None

    yield

    current_handler = app_logging._app_handler

    if current_handler is not None:
        root_logger.removeHandler(current_handler)
        current_handler.close()

    root_logger.handlers[:] = original_root_handlers
    root_logger.setLevel(original_root_level)

    for name, state in original_logger_states.items():
        logger = logging.getLogger(name)
        logger.setLevel(state["level"])
        logger.handlers[:] = state["handlers"]
        logger.propagate = state["propagate"]

    app_logging._app_handler = original_app_handler


def create_settings(environment="testing"):
    return Settings(
        _env_file=None,
        DATABASE_URL="sqlite:///test.db",
        SECRET_KEY="x" * 32,
        ENVIRONMENT=environment,
    )


def test_json_formatter_outputs_valid_json_with_request_id(log_record):
    token = request_id_var.set("test-request-123")

    try:
        RequestIdFilter().filter(log_record)

        parsed = json.loads(JSONFormatter().format(log_record))

        assert parsed["message"] == "Test log message"
        assert parsed["request_id"] == "test-request-123"
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test_logger"

    finally:
        request_id_var.reset(token)


def test_request_id_filter_preserves_explicit_request_id(log_record):
    log_record.request_id = "explicit-request-id"

    token = request_id_var.set("context-request-id")

    try:
        RequestIdFilter().filter(log_record)

        assert log_record.request_id == "explicit-request-id"

    finally:
        request_id_var.reset(token)


@pytest.mark.parametrize(
    "formatter",
    [DevelopmentFormatter(), JSONFormatter()],
    ids=["development", "json"],
)
def test_logger_exception_output_contains_traceback(formatter):
    logger = logging.getLogger(
        f"test_exception_{type(formatter).__name__}"
    )

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    handler.addFilter(RequestIdFilter())

    previous_level = logger.level
    previous_propagate = logger.propagate

    logger.addHandler(handler)
    logger.setLevel(logging.ERROR)
    logger.propagate = False

    try:
        try:
            raise ValueError("Something went wrong")
        except ValueError:
            logger.exception("An exception occurred")

        output = stream.getvalue()

        assert "An exception occurred" in output
        assert "Traceback (most recent call last)" in output
        assert "ValueError: Something went wrong" in output

        if isinstance(formatter, JSONFormatter):
            parsed = json.loads(output)
            assert parsed["error_type"] == "ValueError"
            assert "exception" in parsed

    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate


@pytest.mark.parametrize(
    "formatter",
    [DevelopmentFormatter(), JSONFormatter()],
    ids=["development", "json"],
)
def test_exc_info_true_outside_exception_block(formatter):
    logger = logging.getLogger(
        f"test_exc_info_{type(formatter).__name__}"
    )

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)

    previous_level = logger.level
    previous_propagate = logger.propagate

    logger.addHandler(handler)
    logger.setLevel(logging.ERROR)
    logger.propagate = False

    try:
        # Python converts exc_info=True into (None, None, None)
        # when there is no active exception.
        logger.error("An error occurred", exc_info=True)

        output = stream.getvalue()

        assert "An error occurred" in output

        if isinstance(formatter, JSONFormatter):
            parsed = json.loads(output)
            assert parsed["message"] == "An error occurred"

    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate


def test_setup_logging_twice_does_not_duplicate_handlers(logging_state):
    setup_logging(create_settings())

    root_logger = logging.getLogger()
    first_handler = app_logging._app_handler

    assert first_handler is not None
    assert root_logger.handlers.count(first_handler) == 1

    setup_logging(create_settings())

    second_handler = app_logging._app_handler

    assert second_handler is not None
    assert root_logger.handlers.count(second_handler) == 1
    assert first_handler not in root_logger.handlers


def test_json_formatter_handles_decimal_log_arguments(log_record):
    log_record.msg = "Product price: %s"
    log_record.args = (Decimal("1499.99"),)

    RequestIdFilter().filter(log_record)

    parsed = json.loads(JSONFormatter().format(log_record))

    assert parsed["message"] == "Product price: 1499.99"


def test_formatter_uses_default_request_id_without_filter(log_record):
    parsed = json.loads(JSONFormatter().format(log_record))

    assert parsed["request_id"] == "-"


def test_request_id_defaults_and_resets():
    assert request_id_var.get() == "-"

    token = request_id_var.set("temporary-request-id")

    assert request_id_var.get() == "temporary-request-id"

    request_id_var.reset(token)

    assert request_id_var.get() == "-"


@pytest.mark.parametrize(
    ("environment", "expected_formatter"),
    [
        ("production", JSONFormatter),
        ("development", DevelopmentFormatter),
        ("testing", DevelopmentFormatter),
    ],
)
def test_setup_logging_selects_correct_formatter(
    logging_state,
    environment,
    expected_formatter,
):
    setup_logging(create_settings(environment))

    handler = app_logging._app_handler

    assert handler is not None
    assert isinstance(handler.formatter, expected_formatter)


def test_setup_logging_configures_uvicorn_loggers(logging_state):
    setup_logging(create_settings())

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)

        assert logger.handlers == []
        assert logger.propagate is True


def test_setup_logging_sets_third_party_loggers_to_warning(logging_state):
    third_party_loggers = (
        "pdfminer",
        "httpx",
        "chromadb",
        "sqlalchemy.engine",
        "sqlalchemy.pool",
    )

    for name in third_party_loggers:
        logging.getLogger(name).setLevel(logging.DEBUG)

    setup_logging(create_settings())

    for name in third_party_loggers:
        assert logging.getLogger(name).level == logging.WARNING


def test_json_formatter_timestamp_is_valid_utc(log_record):
    RequestIdFilter().filter(log_record)

    parsed = json.loads(JSONFormatter().format(log_record))

    timestamp = parsed["timestamp"]
    parsed_timestamp = datetime.fromisoformat(timestamp)

    assert timestamp.endswith("+00:00")
    assert parsed_timestamp.utcoffset() == timedelta(0)
