"""Restoring an older backup must not bring back an erased candidate (issue #248).

The backup and the restore are real: pg_dump and pg_restore run inside the test's PostgreSQL container, and the
restored copy is a separate database that the application is then pointed at, as an operator would after a restore.
The erasure ledger is a third database, outside the restored one.
"""

import os
from collections.abc import Iterator
from uuid import uuid4

import docker
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from tests.helpers import drain_deletions, login
from tests.integration.test_candidate_deletion import _invite, _rows_mentioning

from skillforge import db, erasure_ledger
from skillforge.config import get_settings
from skillforge.db import get_migration_engine

CLOSED = "urn:skillforge:problem:erasure-reconciliation-pending"


def _admin_url(database: str) -> str:
    return make_url(os.environ["MIGRATION_DATABASE_URL"]).set(database=database).render_as_string(hide_password=False)


def _create_database(name: str) -> None:
    engine = create_engine(_admin_url("postgres"), isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        engine.dispose()


def _drop_database(name: str) -> None:
    engine = create_engine(_admin_url("postgres"), isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name"), {"name": name})
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
    finally:
        engine.dispose()


def _in_container(program: str, *arguments: str) -> None:
    """Run a PostgreSQL client program inside the test container as the test superuser."""
    container = docker.from_env().containers.get(os.environ["SKILLFORGE_TEST_POSTGRES_CONTAINER"])
    user = make_url(os.environ["MIGRATION_DATABASE_URL"]).username or ""
    result = container.exec_run([program, "-U", user, *arguments])
    assert result.exit_code == 0, result.output.decode(errors="replace")


def _switch_application_database(name: str) -> None:
    """Point the API and the worker code at another database, as a restart against a restored copy would."""
    for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL"):
        os.environ[key] = make_url(os.environ[key]).set(database=name).render_as_string(hide_password=False)
    get_settings.cache_clear()
    if db._engine is not None:
        db._engine.dispose()
    db._engine = None
    db._session_factory = None
    erasure_ledger.reset()


@pytest.fixture
def ledger(monkeypatch) -> Iterator[str]:
    name = "ledger_" + uuid4().hex[:12]
    _create_database(name)
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", _admin_url(name))
    get_settings.cache_clear()
    erasure_ledger.reset()
    original = {key: os.environ[key] for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL")}
    try:
        yield name
    finally:
        os.environ.update(original)
        monkeypatch.delenv("SKILLFORGE_ERASURE_LEDGER_URL", raising=False)
        _switch_application_database(make_url(original["DATABASE_URL"]).database or "")
        _drop_database(name)


def test_restoring_an_older_backup_does_not_bring_back_an_erased_candidate(client: TestClient, ledger: str) -> None:
    source = make_url(os.environ["DATABASE_URL"]).database
    restored = "restored_" + uuid4().hex[:12]
    dump = f"/tmp/{restored}.dump"
    # 1. A synthetic candidate, with an invitation mail still waiting in the outbox.
    email = f"restore-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    assert erasure_ledger.gate_open()
    # 2. A backup.
    _in_container("pg_dump", "-d", source, "-Fc", "-f", dump)
    # 3. The candidate is erased; the deletion job records the erasure in the ledger before it commits.
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202
    assert drain_deletions() == 1
    assert _rows_mentioning(email) == {}
    assert [subject for _organization, subject in erasure_ledger.ledger_entries()] == [candidate_id]
    try:
        # 4. The earlier backup is restored into a new database, and the application is pointed at it.
        _create_database(restored)
        _in_container("pg_restore", "-d", restored, dump)
        _switch_application_database(restored)
        assert "candidates" in _rows_mentioning(email), "the restore brought the personal data back"
        # Until reconciliation, nothing reads or mails the restored data: the API and the worker fail closed.
        assert not erasure_ledger.gate_open()
        assert erasure_ledger.missing()
        login_attempt = client.post("/api/v1/auth/dev-login", json={"email": "admin@acme.test"})
        assert login_attempt.status_code == 503
        assert login_attempt.json()["type"] == CLOSED
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200
        from skillforge.worker import dispatch_deletions_task, dispatch_invitation_mail_task

        assert dispatch_invitation_mail_task() == 0
        assert dispatch_deletions_task() == 0
        with get_migration_engine().connect() as connection:
            unsent = connection.execute(
                text("SELECT count(*) FROM outbox_messages WHERE payload ->> 'recipient' = :email AND published_at IS NULL"), {"email": email}
            ).scalar_one()
        assert unsent == 1, "the invitation mail must not have been sent from the restored outbox"
        # 5. Reconciliation re-applies the erasure.
        assert erasure_ledger.reconcile() == {"reapplied": 1, "markersOnly": 0}
        # 6. The erased candidate's data is gone again, and the application reopens.
        assert _rows_mentioning(email) == {}
        assert erasure_ledger.missing() == {}
        assert erasure_ledger.gate_open()
        login(client, "admin@acme.test")
        listed = client.get("/api/v1/candidates", params={"email": email})
        assert listed.status_code == 200 and listed.json()["data"] == []
        with get_migration_engine().connect() as connection:
            reconciled = connection.execute(
                text("SELECT metadata FROM audit_events WHERE action = 'candidate.erasure_reconciled' AND resource_id = :id"), {"id": candidate_id}
            ).scalar_one()
        assert reconciled["reapplied"] is True
        # Running it again changes nothing.
        assert erasure_ledger.reconcile() == {"reapplied": 0, "markersOnly": 0}
    finally:
        _switch_application_database(source or "")
        _drop_database(restored)
        docker.from_env().containers.get(os.environ["SKILLFORGE_TEST_POSTGRES_CONTAINER"]).exec_run(["rm", "-f", dump])


def test_an_unreachable_ledger_keeps_the_application_closed(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", "postgresql+psycopg://ledger:x@127.0.0.1:1/skillforge_erasure_ledger")
    get_settings.cache_clear()
    erasure_ledger.reset()
    try:
        assert not erasure_ledger.gate_open()
        response = client.get("/api/v1/me")
        assert response.status_code == 503
        assert response.json()["type"] == CLOSED
        with pytest.raises(Exception):  # noqa: B017 - any connection error: reconciliation cannot complete
            erasure_ledger.reconcile()
    finally:
        monkeypatch.delenv("SKILLFORGE_ERASURE_LEDGER_URL")
        get_settings.cache_clear()
        erasure_ledger.reset()


def test_an_erasure_is_not_committed_when_the_ledger_cannot_record_it(client: TestClient, monkeypatch) -> None:
    email = f"ledger-down-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202

    def unavailable(*_args, **_kwargs):
        raise ConnectionError("ledger unavailable")

    monkeypatch.setattr(erasure_ledger, "record", unavailable)
    assert drain_deletions() == 0
    with get_migration_engine().connect() as connection:
        candidate = connection.execute(text("SELECT email, status FROM candidates WHERE id = :id"), {"id": candidate_id}).one()
        markers = connection.execute(text("SELECT count(*) FROM erasure_events WHERE subject_id = :id"), {"id": candidate_id}).scalar_one()
        attempts = connection.execute(
            text("SELECT attempts FROM outbox_messages WHERE payload ->> 'candidateId' = :id AND event_type = 'candidate.deletion_requested'"),
            {"id": candidate_id},
        ).scalar_one()
    assert candidate.email == email and candidate.status == "deletion_pending"
    assert markers == 0
    assert attempts == 1


def test_existing_erasures_are_copied_to_a_new_ledger(client: TestClient, ledger: str, monkeypatch) -> None:
    candidate_id = _invite(client, f"before-ledger-{uuid4().hex[:8]}@example.test")
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202
    # The erasure happens while no ledger is configured, as before this feature.
    monkeypatch.delenv("SKILLFORGE_ERASURE_LEDGER_URL")
    get_settings.cache_clear()
    assert drain_deletions() == 1
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", _admin_url(ledger))
    get_settings.cache_clear()
    erasure_ledger.reset()
    assert erasure_ledger.gate_open()
    assert any(subject == candidate_id for _org, subject in erasure_ledger.ledger_entries())
