from __future__ import annotations

import logging
import os
import sys

import structlog
from structlog.contextvars import get_contextvars


def _add_standard_fields(logger, method_name, event_dict):
    log_level = event_dict.get("level", method_name).upper()
    context = get_contextvars()
    event_dict["level"] = log_level
    event_dict.setdefault("timestamp", None)
    event_dict.setdefault("poc_id", os.getenv("POC_ID", "POC-01"))
    try:
        event_dict.setdefault("phase", int(os.getenv("PHASE", "1")))
    except ValueError:
        event_dict.setdefault("phase", 1)
    event_dict.setdefault("associate_id", os.getenv("ASSOCIATE_ID", "unknown"))
    event_dict.setdefault("operation", event_dict.get("event", "application"))
    event_dict.setdefault("duration_ms", 0)
    event_dict.setdefault("status", "failure" if log_level == "ERROR" else "success")
    event_dict.setdefault("error", None)
    event_dict.setdefault("request_id", context.get("request_id", "system"))
    return event_dict


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, None)
    if not isinstance(level, int):
        raise ValueError(f"Invalid LOG_LEVEL: {level_name}")

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            _add_standard_fields,
            structlog.processors.JSONRenderer(),
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
        force=True,
    )
