"""Celery entrypoint. Phase 1 knowledge scoring also runs in the submit transaction."""

from celery import Celery

from skillforge.config import get_settings
from skillforge.db import session_factory
from skillforge.services import evaluate_attempt

celery_app = Celery("skillforge", broker=get_settings().redis_url, backend=get_settings().redis_url)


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
