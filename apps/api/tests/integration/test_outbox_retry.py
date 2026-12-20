"""Outbox consumers back off with jitter, stop at a bound, and dead-lettered rows never block newer ones."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.integration.test_evaluation_outbox import _submitted_choice
from tests.integration.test_invitation_mail import _invite

from skillforge.db import get_migration_engine
from skillforge.notifications import dispatch as mail_dispatch
from skillforge.outbox import EVALUATION, MAIL


def _row(event_type: str, key: str, value: str) -> dict:
    with get_migration_engine().begin() as connection:
        return dict(
            connection.execute(
                text(
                    f"""
                    SELECT id, attempts, available_at > now() AS waiting, dead_lettered_at, published_at, payload
                    FROM outbox_messages WHERE event_type = :event_type AND payload ->> '{key}' = :value
                    """
                ),
                {"event_type": event_type, "value": value},
            )
            .mappings()
            .one()
        )


def _refuse(**kwargs: object) -> None:
    raise ConnectionError("smtp unavailable")


def test_a_failed_invitation_backs_off_instead_of_spinning(client: TestClient, monkeypatch) -> None:
    invited = _invite(client, "retry.mail@example.test")
    monkeypatch.setattr(mail_dispatch, "send_invitation", _refuse)
    assert mail_dispatch.dispatch_invitation_mail() == 0
    first = _row("notification.invitation", "assignmentId", invited["assignmentId"])
    assert first["attempts"] == 1 and first["waiting"] is True and first["dead_lettered_at"] is None
    # The next tick does not pick the row up again before its retry time.
    assert mail_dispatch.dispatch_invitation_mail() == 0
    assert _row("notification.invitation", "assignmentId", invited["assignmentId"])["attempts"] == 1
    monkeypatch.undo()
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE outbox_messages SET available_at = now() WHERE id = :id"), {"id": first["id"]})
    assert mail_dispatch.dispatch_invitation_mail() == 1
    with get_migration_engine().begin() as connection:
        state = connection.execute(
            text("SELECT n.state FROM notifications n WHERE n.id = CAST(:id AS uuid)"),
            {"id": first["payload"]["notificationId"]},
        ).scalar_one()
    assert state == "sent"


def test_an_invitation_dead_letters_at_the_bound_and_drops_its_token(client: TestClient, monkeypatch) -> None:
    dead = _invite(client, "dead.mail@example.test")
    row = _row("notification.invitation", "assignmentId", dead["assignmentId"])
    assert "tokenCipher" in row["payload"]
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE outbox_messages SET attempts = :n WHERE id = :id"), {"n": MAIL.max_attempts - 1, "id": row["id"]})
    monkeypatch.setattr(mail_dispatch, "send_invitation", _refuse)
    assert mail_dispatch.dispatch_invitation_mail() == 0
    monkeypatch.undo()
    after = _row("notification.invitation", "assignmentId", dead["assignmentId"])
    assert after["dead_lettered_at"] is not None
    assert "tokenCipher" not in after["payload"]
    assert after["payload"]["undeliverable"] is True
    # A dead-lettered row is no longer offered, so a newer invitation is still delivered.
    fresh = _invite(client, "fresh.mail@example.test")
    with get_migration_engine().begin() as connection:
        offered = connection.execute(text("SELECT id FROM skillforge_unpublished_invitation_mail()")).scalars().all()
    assert row["id"] not in offered
    assert mail_dispatch.dispatch_invitation_mail() == 1
    assert _row("notification.invitation", "assignmentId", fresh["assignmentId"])["published_at"] is not None


def test_a_failing_evaluation_backs_off_and_dead_letters_at_the_bound(client: TestClient, monkeypatch) -> None:
    from skillforge.evaluation import dispatch as evaluation_dispatch

    attempt_id = _submitted_choice(client, "retry-eval", "retry.eval@example.test")

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("strategy unavailable")

    monkeypatch.setattr(evaluation_dispatch, "evaluate_attempt", broken)
    assert evaluation_dispatch.dispatch_evaluations() == 0
    row = _row("evaluation.requested", "attemptId", attempt_id)
    assert row["attempts"] == 1 and row["waiting"] is True and row["dead_lettered_at"] is None
    assert evaluation_dispatch.dispatch_evaluations() == 0
    assert _row("evaluation.requested", "attemptId", attempt_id)["attempts"] == 1
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE outbox_messages SET attempts = :n, available_at = now() WHERE id = :id"),
            {"n": EVALUATION.max_attempts - 1, "id": row["id"]},
        )
    assert evaluation_dispatch.dispatch_evaluations() == 0
    assert _row("evaluation.requested", "attemptId", attempt_id)["dead_lettered_at"] is not None
    monkeypatch.undo()
    assert evaluation_dispatch.dispatch_evaluations() == 0
