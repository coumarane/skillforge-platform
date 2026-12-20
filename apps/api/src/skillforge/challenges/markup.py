"""Reject raw HTML in author Markdown. Candidate views never receive unsanitized HTML."""

from __future__ import annotations

import re

from skillforge.errors import ValidationFailed

_HTML = re.compile(r"<")


def reject_html(value: str, *, field: str) -> str:
    if "\x00" in value:
        raise ValidationFailed(
            "null bytes are not allowed",
            errors=[{"field": field, "code": "null_byte", "message": "null bytes are not allowed"}],
        )
    if _HTML.search(value):
        raise ValidationFailed(
            "raw HTML is not allowed",
            errors=[{"field": field, "code": "html_not_allowed", "message": "raw HTML is not allowed"}],
        )
    return value
