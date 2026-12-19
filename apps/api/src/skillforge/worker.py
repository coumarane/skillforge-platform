"""Celery entrypoint. Phase 1 knowledge scoring also runs in the submit transaction."""

from celery import Celery

from skillforge.config import get_settings
from skillforge.db import session_factory
from skillforge.services import evaluate_attempt

celery_app = Celery("skillforge", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery_app.conf.beat_schedule = {
    "dispatch-invitation-mail": {
        "task": "skillforge.dispatch_invitation_mail",
        "schedule": 2.0,
    },
    "expire-due-attempts": {
        "task": "skillforge.expire_due_attempts",
        "schedule": 15.0,
    },
}


@celery_app.task(name="skillforge.expire_due_attempts")
def expire_due_attempts_task() -> int:
    from skillforge.services import expire_due_attempts

    return expire_due_attempts()


@celery_app.task(name="skillforge.dispatch_invitation_mail")
def dispatch_invitation_mail_task() -> int:
    from skillforge.notifications.dispatch import dispatch_invitation_mail

    return dispatch_invitation_mail()


@celery_app.task(name="skillforge.evaluate_attempt")
def evaluate_attempt_task(organization_id: str, attempt_id: str) -> None:
    from uuid import UUID

    session = session_factory()()
    try:
        evaluate_attempt(session, UUID(organization_id), UUID(attempt_id))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
