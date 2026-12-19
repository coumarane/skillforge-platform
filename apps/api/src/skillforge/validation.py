"""Map FastAPI request validation failures onto the SkillForge problem body."""

from __future__ import annotations

from typing import Any

from fastapi.exceptions import RequestValidationError


def json_pointer(location: tuple[Any, ...] | list[Any]) -> str:
    parts = [str(part) for part in location if part not in {"body", "query", "path", "header", "cookie"}]
    if not parts:
        return "/"
    escaped = [part.replace("~", "~0").replace("/", "~1") for part in parts]
    return "/" + "/".join(escaped)


def validation_errors(exc: RequestValidationError) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for item in exc.errors():
        errors.append(
            {
                "field": json_pointer(item.get("loc", ())),
                "code": str(item.get("type", "value_error")),
                "message": str(item.get("msg", "invalid value")),
            }
        )
    return errors
