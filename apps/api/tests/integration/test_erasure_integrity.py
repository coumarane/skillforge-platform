"""Erasure follows immutable candidate ids and the organization, never a caller-supplied email (issue #247)."""

import json
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from tests.helpers import drain_deletions, join_organization, login
from tests.integration.test_candidate_deletion import _invite, _rows_mentioning

from skillforge.candidates.deletion import ALREADY_DELETED, DELETED, perform_deletion
from skillforge.config import get_settings
from skillforge.db import apply_context, get_migration_engine, session_factory
from skillforge.ids import uuid7


def _org(slug: str) -> str:
    if slug != "acme":
        # Only acme is seeded for every test; the second organization is created on demand.
        return join_organization("auditor@acme.test", slug, "interviewer")
    with get_migration_engine().connect() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())


def _request_deletion(client: TestClient, candidate_id: str) -> None:
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202


def _other_candidate(slug: str, email: str) -> dict[str, str]:
    """A live candidate written straight to the database, with one notification, its outbox message and a cached
    response, all naming the same address."""
    organization_id = _org(slug)
    candidate_id, notification_id = str(uuid7()), str(uuid7())
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("INSERT INTO candidates (id, organization_id, email, display_name, status) VALUES (:id, :org, :email, 'Other', 'invited')"),
            {"id": candidate_id, "org": organization_id, "email": email},
        )
        connection.execute(
            text(
                """
                INSERT INTO notifications (id, organization_id, candidate_id, recipient, channel, template_key, payload, state)
                VALUES (:id, :org, :candidate, :email, 'email', 'invitation', '{"organizationName": "Other"}', 'sent')
                """
            ),
            {"id": notification_id, "org": organization_id, "candidate": candidate_id, "email": email},
        )
        connection.execute(
            text(
                "INSERT INTO outbox_messages (id, organization_id, event_type, payload) VALUES (:id, :org, 'notification.invitation', CAST(:payload AS jsonb))"
            ),
            {
                "id": str(uuid7()),
                "org": organization_id,
                "payload": json.dumps({"notificationId": notification_id, "candidateId": candidate_id, "recipient": email}),
            },
        )
        connection.execute(
            text(
                """
                INSERT INTO idempotency_keys (organization_id, key, user_id, request_hash, status_code, response, expires_at)
                SELECT :org, :key, id, 'h', 200, CAST(:response AS jsonb), now() + interval '1 day'
                FROM users WHERE email = 'recruiter@acme.test'
                """
            ),
            {"org": organization_id, "key": f"other-{candidate_id}", "response": json.dumps({"results": [{"email": email, "candidateId": candidate_id}]})},
        )
    return {"candidate": candidate_id, "notification": notification_id, "organization": organization_id}


def _untouched(other: dict[str, str], email: str) -> None:
    with get_migration_engine().connect() as connection:
        candidate = connection.execute(text("SELECT email, status FROM candidates WHERE id = :id"), {"id": other["candidate"]}).one()
        recipient = connection.execute(text("SELECT recipient FROM notifications WHERE id = :id"), {"id": other["notification"]}).scalar_one()
        outbox = connection.execute(
            text("SELECT payload ->> 'recipient' FROM outbox_messages WHERE event_type = 'notification.invitation' AND payload ->> 'candidateId' = :id"),
            {"id": other["candidate"]},
        ).scalar_one()
        cached = connection.execute(text("SELECT count(*) FROM idempotency_keys WHERE key = :key"), {"key": f"other-{other['candidate']}"}).scalar_one()
    assert candidate.email == email and candidate.status == "invited"
    assert recipient == email
    assert outbox == email
    assert cached == 1


def test_the_residue_function_no_longer_accepts_an_email() -> None:
    with get_migration_engine().connect() as connection:
        signatures = connection.execute(
            text("SELECT pg_get_function_identity_arguments(oid) FROM pg_proc WHERE proname = 'skillforge_erase_candidate_residue'")
        ).scalars()
        assert list(signatures) == ["p_candidate uuid"]


def test_a_new_notification_records_its_candidate(client: TestClient) -> None:
    email = f"linked-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    with get_migration_engine().connect() as connection:
        row = connection.execute(text("SELECT candidate_id FROM notifications WHERE recipient = :email"), {"email": email}).scalar_one()
        payload = connection.execute(
            text("SELECT payload ->> 'candidateId' FROM outbox_messages WHERE payload ->> 'recipient' = :email"), {"email": email}
        ).scalar_one()
    assert str(row) == candidate_id
    assert payload == candidate_id


def test_a_notification_cannot_name_a_candidate_of_another_organization(client: TestClient) -> None:
    candidate_id = _invite(client, f"fk-{uuid4().hex[:8]}@example.test")
    with get_migration_engine().begin() as connection, pytest.raises(DBAPIError, match="notifications_candidate_fk"):
        connection.execute(
            text(
                """
                INSERT INTO notifications (id, organization_id, candidate_id, recipient, channel, template_key, payload, state)
                VALUES (gen_random_uuid(), :org, :candidate, 'x@example.test', 'email', 'invitation', '{}', 'sent')
                """
            ),
            {"org": _org("globex"), "candidate": candidate_id},
        )


def test_an_address_differing_only_in_case_keeps_the_other_candidates_mail(client: TestClient) -> None:
    email = f"dup-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    # The unique index is case-sensitive, so an import can hold the same address in another case.
    other = _other_candidate("acme", email.upper())
    _request_deletion(client, candidate_id)
    assert drain_deletions() == 1
    _untouched(other, email.upper())
    with get_migration_engine().connect() as connection:
        erased = connection.execute(text("SELECT recipient FROM notifications WHERE candidate_id = :id"), {"id": candidate_id}).scalars().all()
    assert erased and set(erased) == {"erased"}


def test_mail_without_a_candidate_link_is_not_erased_by_address(client: TestClient) -> None:
    email = f"unlinked-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    with get_migration_engine().begin() as connection:
        unlinked = connection.execute(
            text(
                """
                INSERT INTO notifications (id, organization_id, recipient, channel, template_key, payload, state)
                VALUES (gen_random_uuid(), :org, :email, 'email', 'invitation', '{}', 'sent') RETURNING id
                """
            ),
            {"org": _org("acme"), "email": email},
        ).scalar_one()
    _request_deletion(client, candidate_id)
    assert drain_deletions() == 1
    with get_migration_engine().connect() as connection:
        assert connection.execute(text("SELECT recipient FROM notifications WHERE id = :id"), {"id": unlinked}).scalar_one() == email


def test_mail_sent_before_an_address_change_is_erased(client: TestClient) -> None:
    old, new = f"old-{uuid4().hex[:8]}@example.test", f"new-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, old)
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE candidates SET email = :new WHERE id = :id"), {"new": new, "id": candidate_id})
        # A failed batch row names only the address the request used.
        connection.execute(
            text(
                """
                INSERT INTO idempotency_keys (organization_id, key, user_id, request_hash, status_code, response, expires_at)
                SELECT :org, :key, id, 'h', 200, CAST(:response AS jsonb), now() + interval '1 day'
                FROM users WHERE email = 'recruiter@acme.test'
                """
            ),
            {"org": _org("acme"), "key": f"batch-{candidate_id}", "response": json.dumps({"results": [{"email": old, "status": "failed"}]})},
        )
    assert {"notifications", "outbox_messages", "idempotency_keys"} <= set(_rows_mentioning(old))
    _request_deletion(client, candidate_id)
    assert drain_deletions() == 1
    assert _rows_mentioning(old) == {}
    assert _rows_mentioning(new) == {}


def test_erasure_in_one_organization_leaves_the_same_address_in_another(client: TestClient) -> None:
    email = f"tenant-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    other = _other_candidate("globex", email)
    _request_deletion(client, candidate_id)
    assert drain_deletions() == 1
    _untouched(other, email)


def _app_connection_call(organization_id: str, sql: str, params: dict) -> None:
    engine = create_engine(get_settings().database_url)
    try:
        with engine.connect() as connection, connection.begin():
            connection.execute(text("SELECT set_config('app.current_organization_id', :org, true)"), {"org": organization_id})
            connection.execute(text(sql), params)
    finally:
        engine.dispose()


def test_the_residue_function_refuses_a_candidate_not_pending_deletion(client: TestClient) -> None:
    candidate_id = _invite(client, f"live-{uuid4().hex[:8]}@example.test")
    with pytest.raises(DBAPIError, match="not pending deletion"):
        _app_connection_call(_org("acme"), "SELECT skillforge_erase_candidate_residue(:id)", {"id": candidate_id})


def test_the_residue_function_refuses_a_candidate_of_another_organization(client: TestClient) -> None:
    email = f"cross-{uuid4().hex[:8]}@example.test"
    other = _other_candidate("globex", email)
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE candidates SET status = 'deletion_pending' WHERE id = :id"), {"id": other["candidate"]})
    with pytest.raises(DBAPIError, match="not pending deletion"):
        _app_connection_call(_org("acme"), "SELECT skillforge_erase_candidate_residue(:id)", {"id": other["candidate"]})
    with get_migration_engine().connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM idempotency_keys WHERE key = :key"), {"key": f"other-{other['candidate']}"}).scalar_one() == 1


def test_the_residue_function_refuses_a_held_candidate(client: TestClient) -> None:
    candidate_id = _invite(client, f"held-{uuid4().hex[:8]}@example.test")
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE candidates SET status = 'deletion_pending', legal_hold = true WHERE id = :id"), {"id": candidate_id})
    with pytest.raises(DBAPIError, match="not pending deletion"):
        _app_connection_call(_org("acme"), "SELECT skillforge_erase_candidate_residue(:id)", {"id": candidate_id})


def test_concurrent_deletions_erase_once(client: TestClient) -> None:
    email = f"race-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    _request_deletion(client, candidate_id)
    organization_id = _org("acme")
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    errors: list[BaseException] = []

    def run() -> None:
        session = session_factory()()
        try:
            apply_context(session, organization_id=organization_id, user_id=None, candidate_id=None, platform_admin=False)
            barrier.wait(timeout=10)
            outcomes.append(perform_deletion(session, organization_id, candidate_id, "race"))
            session.commit()
        except BaseException as error:  # noqa: BLE001 - reported to the test thread
            errors.append(error)
            session.rollback()
        finally:
            session.close()

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not errors, errors
    assert sorted(outcomes) == sorted([DELETED, ALREADY_DELETED])
    with get_migration_engine().connect() as connection:
        markers = connection.execute(text("SELECT count(*) FROM erasure_events WHERE subject_id = :id"), {"id": candidate_id}).scalar_one()
        erased = connection.execute(
            text("SELECT count(*) FROM audit_events WHERE action = 'candidate.erased' AND resource_id = :id"), {"id": candidate_id}
        ).scalar_one()
    assert markers == 1
    assert erased == 1
    assert _rows_mentioning(email) == {}


def test_a_job_whose_candidate_is_no_longer_pending_is_closed_without_erasure(client: TestClient) -> None:
    email = f"stale-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    _request_deletion(client, candidate_id)
    with get_migration_engine().begin() as connection:
        # The request no longer stands, for example after an operator restored the status.
        connection.execute(text("UPDATE candidates SET status = 'invited' WHERE id = :id"), {"id": candidate_id})
    assert drain_deletions() == 0
    with get_migration_engine().connect() as connection:
        assert connection.execute(text("SELECT email FROM candidates WHERE id = :id"), {"id": candidate_id}).scalar_one() == email
        open_jobs = connection.execute(
            text(
                """
                SELECT count(*) FROM outbox_messages
                WHERE payload ->> 'candidateId' = :id AND published_at IS NULL AND event_type = 'candidate.deletion_requested'
                """
            ),
            {"id": candidate_id},
        ).scalar_one()
        skipped = connection.execute(
            text("SELECT metadata ->> 'reason' FROM audit_events WHERE action = 'candidate.deletion_skipped' AND resource_id = :id"), {"id": candidate_id}
        ).scalar_one()
    assert open_jobs == 0
    assert skipped == "stale"


def test_a_job_naming_a_candidate_of_another_organization_erases_nothing(client: TestClient) -> None:
    email = f"foreign-{uuid4().hex[:8]}@example.test"
    other = _other_candidate("globex", email)
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE candidates SET status = 'deletion_pending' WHERE id = :id"), {"id": other["candidate"]})
        connection.execute(
            text(
                """
                INSERT INTO outbox_messages (id, organization_id, event_type, payload)
                VALUES (:id, :org, 'candidate.deletion_requested', CAST(:payload AS jsonb))
                """
            ),
            {"id": str(uuid7()), "org": _org("acme"), "payload": json.dumps({"candidateId": other["candidate"], "correlationId": "foreign"})},
        )
    assert drain_deletions() == 0
    with get_migration_engine().connect() as connection:
        assert connection.execute(text("SELECT email FROM candidates WHERE id = :id"), {"id": other["candidate"]}).scalar_one() == email
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE candidates SET status = 'invited' WHERE id = :id"), {"id": other["candidate"]})
    _untouched(other, email)


def test_a_second_run_after_erasure_changes_nothing(client: TestClient) -> None:
    candidate_id = _invite(client, f"twice-{uuid4().hex[:8]}@example.test")
    _request_deletion(client, candidate_id)
    assert drain_deletions() == 1
    organization_id = _org("acme")
    session = session_factory()()
    try:
        apply_context(session, organization_id=organization_id, user_id=None, candidate_id=None, platform_admin=False)
        assert perform_deletion(session, organization_id, candidate_id, "again") == ALREADY_DELETED
        session.commit()
    finally:
        session.close()


def test_the_migration_links_existing_mail_through_ids_only(client: TestClient) -> None:
    import importlib.util
    from pathlib import Path

    from tests.integration.test_candidate_deletion import _take_and_publish

    path = Path(__file__).resolve().parents[2] / "alembic/versions/0026_erasure_by_candidate_id.py"
    spec = importlib.util.spec_from_file_location("migration_0026", path)
    assert spec and spec.loader
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    email = f"legacy-{uuid4().hex[:8]}@example.test"
    candidate_id, _attempt_id = _take_and_publish(client, email, "Legacy")
    with get_migration_engine().begin() as connection:
        templates = connection.execute(text("SELECT template_key FROM notifications WHERE candidate_id = :id"), {"id": candidate_id}).scalars().all()
        assert set(templates) == {"invitation", "report_published"}
        # Rows written before 0026 had no candidate id.
        connection.execute(text("UPDATE notifications SET candidate_id = NULL WHERE candidate_id = :id"), {"id": candidate_id})
        connection.execute(text(migration.BACKFILL))
        relinked = connection.execute(text("SELECT template_key FROM notifications WHERE candidate_id = :id"), {"id": candidate_id}).scalars().all()
    assert sorted(relinked) == sorted(templates)
