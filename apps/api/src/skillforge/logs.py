"""One JSON object per line on stdout (OBSERVABILITY_STRATEGY section 2).

Only allow-listed fields leave the process. Callers pass identifiers and
counts, never tokens, answer keys, submission bodies, email addresses,
names, or exception text: an exception message can quote any of these, so
only its class is logged.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

LOGGER_NAME = "skillforge"
FIELDS = (
    "correlation_id",
    "organization_id",
    "user_id",
    "method",
    "route",
    "status",
    "duration_ms",
    "task",
    "event_type",
    "message_id",
    "attempts",
    "dead_lettered",
    "error_type",
    "count",
)


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "message": record.getMessage() if record.name.startswith(LOGGER_NAME) else _foreign_message(record),
            "service": self.service,
            "logger": record.name,
        }
        for field in FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                line[field] = value if isinstance(value, int | float | bool) else str(value)
        if record.exc_info and record.exc_info[0] is not None:
            line["error_type"] = record.exc_info[0].__name__
        return json.dumps(line, separators=(",", ":"))


def _foreign_message(record: logging.LogRecord) -> str:
    # Library messages (uvicorn, celery) are kept, but their arguments are
    # dropped: they can carry request lines, task arguments or results.
    return str(record.msg)


def configure(service: str) -> None:
    """Route every logger through one JSON handler on stdout. Idempotent."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error", "celery", "celery.app.trace"):
        library = logging.getLogger(name)
        library.handlers = []
        library.propagate = True
    # Uvicorn's access line includes the raw query string, which can carry an
    # OIDC code or state. The API writes its own access line instead.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
    access.disabled = True


def logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)


def outbox_failure(
    *,
    event_type: str,
    message_id: Any,
    organization_id: Any,
    attempts: int,
    error: BaseException,
    dead_lettered: bool = False,
) -> None:
    logger().warning(
        "outbox message failed",
        extra={
            "event_type": event_type,
            "message_id": str(message_id),
            "organization_id": str(organization_id),
            "attempts": attempts,
            "dead_lettered": dead_lettered,
            "error_type": type(error).__name__,
        },
    )
