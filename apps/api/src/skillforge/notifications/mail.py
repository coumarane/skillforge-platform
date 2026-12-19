"""SMTP delivery. Local compose uses Mailpit. Message bodies are never logged."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from skillforge.config import get_settings
from skillforge.errors import Unavailable


def send_invitation(*, recipient: str, organization_name: str, assessment_title: str, link: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        raise Unavailable("mail delivery is not configured")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = f"{organization_name}: {assessment_title}"
    message.set_content(f"{organization_name} invited you to {assessment_title}.\n\nOpen this single-use link to begin:\n{link}\n")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            client.send_message(message)
    except OSError as error:
        raise Unavailable("mail delivery failed") from error
