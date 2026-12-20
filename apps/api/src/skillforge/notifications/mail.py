"""SMTP delivery. Local compose uses Mailpit. Message bodies are never logged."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from skillforge.config import get_settings
from skillforge.errors import Unavailable
from skillforge.notifications.templates import invitation, report_published


def _send(*, recipient: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        raise Unavailable("mail delivery is not configured")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            client.send_message(message)
    except OSError as error:
        raise Unavailable("mail delivery failed") from error


def send_invitation(
    *,
    recipient: str,
    organization_name: str,
    assessment_title: str,
    link: str,
    retention_days: int | None,
    privacy_notice_url: str = "",
) -> None:
    subject, body = invitation(
        organization_name=organization_name,
        assessment_title=assessment_title,
        link=link,
        retention_days=retention_days,
        privacy_notice_url=privacy_notice_url,
    )
    _send(recipient=recipient, subject=subject, body=body)


def send_report_published(*, recipient: str, organization_name: str, assessment_title: str) -> None:
    subject, body = report_published(organization_name=organization_name, assessment_title=assessment_title)
    _send(recipient=recipient, subject=subject, body=body)
