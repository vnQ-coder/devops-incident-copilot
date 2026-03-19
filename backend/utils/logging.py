"""Structured logging setup (request_id, level, duration)."""
from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_logging(service_name: str = "backend") -> None:
    """Configure structlog for JSON structured logs."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.dev.set_exc_info,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )
    # Reduce noise from uvicorn
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.BoundLogger:
    """Return a structlog logger bound to the given name."""
    return structlog.get_logger(name)


def bind_request_id(logger: structlog.BoundLogger, request_id: str) -> structlog.BoundLogger:
    """Bind request_id to logger for the request lifecycle."""
    return logger.bind(request_id=request_id)
