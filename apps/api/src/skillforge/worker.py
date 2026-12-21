"""Celery entrypoint. Submit writes the evaluation outbox; the worker scores."""

from typing import Any

from celery import Celery
from celery.signals import setup_logging

from skillforge.config import get_settings
from skillforge.db import session_factory
from skillforge.erasure_ledger import gate_open, require_open
from skillforge.logs import configure as configure_logs
from skillforge.services import evaluate_attempt


@setup_logging.connect
def _json_logs(**_: Any) -> None:
    # Connecting this signal stops Celery from installing its own text logging.
    configure_logs("worker")


celery_app = Celery("skillforge", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery_app.conf.beat_schedule = {
    "dispatch-invitation-mail": {
        "task": "skillforge.dispatch_invitation_mail",
        "schedule": 2.0,
    },
    "dispatch-report-mail": {
        "task": "skillforge.dispatch_report_mail",
        "schedule": 2.0,
    },
    "expire-due-attempts": {
        "task": "skillforge.expire_due_attempts",
        "schedule": 15.0,
    },
    "dispatch-evaluations": {
        "task": "skillforge.dispatch_evaluations",
        "schedule": 2.0,
    },
    "dispatch-deletions": {
        "task": "skillforge.dispatch_deletions",
        "schedule": 2.0,
    },
    "sweep-retention": {
        "task": "skillforge.sweep_retention",
        "schedule": 60.0,
    },
}


@celery_app.task(name="skillforge.expire_due_attempts")
def expire_due_attempts_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.services import expire_due_attempts

    return expire_due_attempts()


@celery_app.task(name="skillforge.dispatch_invitation_mail")
def dispatch_invitation_mail_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.notifications.dispatch import dispatch_invitation_mail

    return dispatch_invitation_mail()


@celery_app.task(name="skillforge.dispatch_report_mail")
def dispatch_report_mail_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.notifications.dispatch import dispatch_report_mail

    return dispatch_report_mail()


@celery_app.task(name="skillforge.dispatch_evaluations")
def dispatch_evaluations_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.evaluation.dispatch import dispatch_evaluations

    return dispatch_evaluations()


@celery_app.task(name="skillforge.dispatch_deletions")
def dispatch_deletions_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.candidates.deletion import dispatch_deletions

    return dispatch_deletions()


@celery_app.task(name="skillforge.sweep_retention")
def sweep_retention_task() -> int:
    if not gate_open():
        # A restored database may hold erased candidates: no mail, scoring or deletion until reconciled (#248).
        return 0
    from skillforge.candidates.deletion import sweep_retention

    return sweep_retention()


@celery_app.task(name="skillforge.evaluate_attempt")
def evaluate_attempt_task(organization_id: str, attempt_id: str) -> None:
    from uuid import UUID

    require_open()

    session = session_factory()()
    try:
        evaluate_attempt(session, UUID(organization_id), UUID(attempt_id))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
