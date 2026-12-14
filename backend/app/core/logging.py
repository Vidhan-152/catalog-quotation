from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings


# Current request's correlation ID.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

# Only our own handler is tracked, so other handlers
# (for example pytest's caplog) are never removed.
_app_handler: logging.Handler | None = None


def get_timestamp(record: logging.LogRecord, *, local: bool) -> str:
    """Return an ISO-8601 timestamp, in local time or UTC."""
    moment = datetime.fromtimestamp(record.created, tz=timezone.utc)

    if local:
        moment = moment.astimezone()

    return moment.isoformat(timespec="milliseconds")


class RequestIdFilter(logging.Filter):
    """Attach the current request ID without overwriting explicit IDs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()

        return True


class DevelopmentFormatter(logging.Formatter):
    """Readable logs for local development."""

    def format(self, record: logging.LogRecord) -> str:
        message = (
            f"{get_timestamp(record, local=True)} | "
            f"{record.levelname:<8} | "
            f"{record.name} | "
            f"request_id={getattr(record, 'request_id', '-')} | "
            f"{record.getMessage()}"
        )

        if record.exc_info and record.exc_info[0] is not None:
            message += "\n" + self.formatException(record.exc_info)

        if record.stack_info:
            message += "\n" + self.formatStack(record.stack_info)

        return message


class JSONFormatter(logging.Formatter):
    """Structured JSON logs with UTC timestamps for production."""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": get_timestamp(record, local=False),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }

        if record.exc_info and record.exc_info[0] is not None:
            log_data["error_type"] = record.exc_info[0].__name__
            log_data["exception"] = self.formatException(record.exc_info)

        if record.stack_info:
            log_data["stack_info"] = self.formatStack(record.stack_info)

        return json.dumps(log_data, default=str)


def setup_logging(settings: Settings) -> None:
    """Configure application-wide logging. Call once at startup."""

    global _app_handler

    root_logger = logging.getLogger()
    root_logger.setLevel(settings.LOG_LEVEL)

    if _app_handler is not None:
        root_logger.removeHandler(_app_handler)
        _app_handler.close()

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())

    if settings.ENVIRONMENT == "production":
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(DevelopmentFormatter())

    root_logger.addHandler(handler)
    _app_handler = handler

    # Route Uvicorn's logs through our handler.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True

    # Quiet noisy libraries. sqlalchemy.engine at INFO would log
    # SQL parameters (prices, customer data).
    for name in (
        "pdfminer",
        "httpx",
        "chromadb",
        "sqlalchemy.engine",
        "sqlalchemy.pool",
    ):
        logging.getLogger(name).setLevel(logging.WARNING)