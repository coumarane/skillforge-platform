"""Publish invitation mail from the outbox and then discard the encrypted token."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from skillforge.config import get_settings
from skillforge.db import apply_context, session_factory
from skillforge.notifications.crypto import decrypt_token
from skillforge.notifications.mail import send_invitation, send_report_published
from skillforge.outbox import MAIL, record_failure


def dispatch_invitation_mail() -> int:
    session = session_factory()()
    sent = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_unpublished_invitation_mail()")).mappings().all()
        for row in rows:
            payload = row["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            apply_context(
                session,
                organization_id=str(row["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            try:
                token = decrypt_token(payload["tokenCipher"])
                link = f"{get_settings().public_app_url}/exam/invite?token={token}"
                send_invitation(
                    recipient=payload["recipient"],
                    organization_name=payload["organizationName"],
                    assessment_title=payload["assessmentTitle"],
                    link=link,
                    retention_days=int(payload["retentionDays"]) if payload.get("retentionDays") else None,
                    privacy_notice_url=str(payload.get("privacyNoticeUrl") or ""),
                )
            except Exception as error:
                session.rollback()
                apply_context(
                    session,
                    organization_id=str(row["organization_id"]),
                    user_id=None,
                    candidate_id=None,
                    platform_admin=False,
                )
                # A dead-lettered invitation will never be sent, so its encrypted token is dropped.
                record_failure(
                    session,
                    row=dict(row),
                    event_type="notification.invitation",
                    policy=MAIL,
                    error=error,
                    terminal_payload={
                        "notificationId": payload["notificationId"],
                        "assignmentId": payload.get("assignmentId"),
                        "recipient": payload.get("recipient"),
                        "undeliverable": True,
                    },
                )
                session.execute(
                    text("UPDATE notifications SET state = 'failed' WHERE id = :id"),
                    {"id": payload["notificationId"]},
                )
                session.commit()
                continue
            cleaned: dict[str, Any] = {
                "notificationId": payload["notificationId"],
                "assignmentId": payload["assignmentId"],
                "recipient": payload["recipient"],
                "organizationName": payload["organizationName"],
                "assessmentTitle": payload["assessmentTitle"],
                "retentionDays": payload.get("retentionDays"),
                "privacyNoticeUrl": payload.get("privacyNoticeUrl") or "",
            }
            session.execute(
                text("UPDATE outbox_messages SET published_at = now(), payload = CAST(:payload AS jsonb) WHERE id = :id"),
                {"id": row["id"], "payload": json.dumps(cleaned)},
            )
            session.execute(
                text(
                    """
                    UPDATE notifications
                    SET state = 'sent', sent_at = now(), payload = CAST(:payload AS jsonb)
                    WHERE id = :id
                    """
                ),
                {
                    "id": payload["notificationId"],
                    "payload": json.dumps(
                        {
                            "organizationName": payload["organizationName"],
                            "assessmentTitle": payload["assessmentTitle"],
                            "retentionDays": payload.get("retentionDays"),
                            "privacyNoticeUrl": payload.get("privacyNoticeUrl") or "",
                        }
                    ),
                },
            )
            session.commit()
            sent += 1
        return sent
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispatch_report_mail() -> int:
    session = session_factory()()
    sent = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_unpublished_report_mail()")).mappings().all()
        for row in rows:
            payload = row["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            apply_context(
                session,
                organization_id=str(row["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            try:
                send_report_published(
                    recipient=payload["recipient"],
                    organization_name=payload["organizationName"],
                    assessment_title=payload["assessmentTitle"],
                )
            except Exception as error:
                session.rollback()
                apply_context(
                    session,
                    organization_id=str(row["organization_id"]),
                    user_id=None,
                    candidate_id=None,
                    platform_admin=False,
                )
                record_failure(session, row=dict(row), event_type="notification.report_published", policy=MAIL, error=error)
                session.execute(
                    text("UPDATE notifications SET state = 'failed' WHERE id = :id"),
                    {"id": payload["notificationId"]},
                )
                session.commit()
                continue
            session.execute(
                text("UPDATE outbox_messages SET published_at = now() WHERE id = :id"),
                {"id": row["id"]},
            )
            session.execute(
                text("UPDATE notifications SET state = 'sent', sent_at = now() WHERE id = :id"),
                {"id": payload["notificationId"]},
            )
            session.commit()
            sent += 1
        return sent
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
