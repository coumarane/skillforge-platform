"""Candidate deletion is asynchronous, idempotent, and skipped under legal hold."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_deletions, drain_evaluations, join_organization, login

from skillforge.candidates.deletion import MAX_ATTEMPTS, sweep_retention
from skillforge.db import get_migration_engine

FORBIDDEN = "urn:skillforge:problem:forbidden"


@pytest.fixture
def retention_sweep():
    """Acme activates automatic deletion with a 30-day period, as an administrator would."""
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE organizations SET retention_days = 30, retention_auto_delete = true WHERE slug = 'acme'"))
    yield
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE organizations SET retention_auto_delete = false, retention_days = NULL WHERE slug = 'acme'"))


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _invite(client: TestClient, email: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"delete-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Delete",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Delete", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email, "displayName": "Delete"})
    assert invited.status_code == 200, invited.text
    with get_migration_engine().begin() as connection:
        candidate_id = connection.execute(
            text("SELECT candidate_id FROM assignments WHERE id = :id"),
            {"id": invited.json()["assignmentId"]},
        ).scalar_one()
    return str(candidate_id)


def _emails(client: TestClient, email: str) -> list[str]:
    listed = client.get("/api/v1/candidates", params={"email": email})
    assert listed.status_code == 200, listed.text
    return [row["email"] for row in listed.json()["data"]]


def test_admin_deletion_is_idempotent_and_hides_the_email(client: TestClient) -> None:
    email = f"erase-{uuid4().hex[:8]}@example.test"
    neighbor_email = f"keep-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    neighbor_id = _invite(client, neighbor_email)
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 403
    login(client, "admin@acme.test")
    assert email in _emails(client, email)
    requested = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert requested.status_code == 202, requested.text
    assert requested.json()["status"] == "deletion_pending"
    assert drain_deletions() == 1
    assert _emails(client, email) == []
    assert client.get(f"/api/v1/candidates/{candidate_id}").status_code == 404
    assert neighbor_email in _emails(client, neighbor_email)
    assert client.get(f"/api/v1/candidates/{neighbor_id}").status_code == 200
    second = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert second.status_code == 200, second.text
    assert second.json() == {"candidateId": candidate_id, "status": "deleted"}
    assert drain_deletions() == 0
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT email, display_name, status FROM candidates WHERE id = :id"),
                {"id": candidate_id},
            )
            .mappings()
            .one()
        )
        neighbor = (
            connection.execute(
                text("SELECT email, status FROM candidates WHERE id = :id"),
                {"id": neighbor_id},
            )
            .mappings()
            .one()
        )
        erasures = connection.execute(
            text("SELECT count(*) FROM erasure_events WHERE subject_id = :id"),
            {"id": candidate_id},
        ).scalar_one()
        events = (
            connection.execute(
                text(
                    """
                SELECT action, metadata::text AS metadata, resource_id
                FROM audit_events
                WHERE action = 'candidate.erased' AND resource_id = :id
                """
                ),
                {"id": candidate_id},
            )
            .mappings()
            .all()
        )
    assert row["email"] is None
    assert row["display_name"] is None
    assert row["status"] == "deleted"
    assert neighbor["email"] == neighbor_email
    assert neighbor["status"] != "deleted"
    assert erasures == 1
    assert len(events) == 1
    assert email not in events[0]["metadata"]
    assert events[0]["resource_id"] == candidate_id


def test_legal_hold_skips_deletion_and_retention(client: TestClient, retention_sweep) -> None:
    email = f"held-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 200
    blocked = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert blocked.status_code == 409
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET retention_delete_at = now() - interval '1 day' WHERE id = :id"),
            {"id": candidate_id},
        )
    assert sweep_retention() == 0
    assert drain_deletions() == 0
    assert email in _emails(client, email)
    assert client.post(f"/api/v1/candidates/{candidate_id}:release-hold").status_code == 200
    assert sweep_retention() == 1
    assert drain_deletions() == 1
    assert _emails(client, email) == []


def test_cross_tenant_delete_returns_404(client: TestClient) -> None:
    candidate_id = _invite(client, f"foreign-{uuid4().hex[:8]}@example.test")
    join_organization("admin@acme.test", "globex", "organization_administrator")
    login(client, "admin@acme.test")
    globex = None
    with get_migration_engine().begin() as connection:
        globex = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert hidden.status_code == 404
    with get_migration_engine().begin() as connection:
        status = connection.execute(text("SELECT status FROM candidates WHERE id = :id"), {"id": candidate_id}).scalar_one()
    assert status != "deleted"
    assert status != "deletion_pending"


def _take_and_publish(client: TestClient, email: str, name: str) -> tuple[str, str]:
    """Invite with an Idempotency-Key, take, submit, score, note, review and publish. Returns candidate and attempt ids."""
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"erase-all-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Erase all",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Erase", "durationSeconds": 1800, **_window()})
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": name},
        headers={"Idempotency-Key": f"erase-{uuid4().hex}"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    attempt_id = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]}).json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item = view["items"][0]
    client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a", "note": f"answer by {name}"}, "draftVersion": item["draftVersion"]},
    )
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    login(client, "interviewer@acme.test")
    noted = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": f"Ask {name} about indexes."})
    assert noted.status_code in (200, 201), noted.text
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/attempts/{attempt_id}/report:publish").status_code == 200
    with get_migration_engine().begin() as connection:
        candidate_id = str(connection.execute(text("SELECT candidate_id FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one())
        row = connection.execute(
            text(
                """
                SELECT e.attempt_item_id, e.criterion_id, e.organization_id
                FROM evaluations e JOIN attempt_items i ON i.id = e.attempt_item_id
                WHERE i.attempt_id = :id LIMIT 1
                """
            ),
            {"id": attempt_id},
        ).one()
        reviewer = connection.execute(text("SELECT id FROM users WHERE email = 'interviewer@acme.test'")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO manual_reviews (id, attempt_item_id, criterion_id, organization_id, reviewer_user_id, score, comments)
                VALUES (gen_random_uuid(), :item, :criterion, :org, :reviewer, 1, :comments)
                """
            ),
            {"item": row[0], "criterion": row[1], "org": row[2], "reviewer": reviewer, "comments": f"{name} explained it well."},
        )
        connection.execute(
            text("UPDATE reports SET snapshot = jsonb_set(snapshot, '{comments}', CAST(:c AS jsonb)) WHERE attempt_id = :id"),
            {"id": attempt_id, "c": f'["{name} explained it well."]'},
        )
    return candidate_id, attempt_id


def _rows_mentioning(needle: str) -> dict[str, int]:
    """Every public table, scanned as text, for a candidate's email or name."""
    found: dict[str, int] = {}
    with get_migration_engine().begin() as connection:
        tables = connection.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")).scalars()
        for table in tables:
            count = connection.execute(
                text(f'SELECT count(*) FROM "{table}" AS t WHERE position(lower(:needle) IN lower(t::text)) > 0'),
                {"needle": needle},
            ).scalar_one()
            if count:
                found[table] = count
    return found


def test_deletion_leaves_no_email_or_name_anywhere_in_the_database(client: TestClient) -> None:
    email = f"erase-all-{uuid4().hex[:8]}@example.test"
    name = f"Ada {uuid4().hex[:8]}"
    candidate_id, attempt_id = _take_and_publish(client, email, name)
    before = _rows_mentioning(email)
    assert {"candidates", "notifications", "outbox_messages"} <= set(before), before
    with get_migration_engine().begin() as connection:
        assignment_id = str(connection.execute(text("SELECT assignment_id FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one())
    assert "idempotency_keys" in _rows_mentioning(assignment_id)
    assert {"attempt_follow_up_notes", "manual_reviews", "reports", "attempt_items"} <= set(_rows_mentioning(name))
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202
    assert drain_deletions() == 1
    assert _rows_mentioning(email) == {}
    assert _rows_mentioning(name) == {}
    assert "idempotency_keys" not in _rows_mentioning(assignment_id)
    with get_migration_engine().begin() as connection:
        payloads = (
            connection.execute(
                text(
                    """
                SELECT s.payload::text FROM submissions s JOIN attempt_items i ON i.id = s.attempt_item_id
                WHERE i.attempt_id = :id
                """
                ),
                {"id": attempt_id},
            )
            .scalars()
            .all()
        )
        score = connection.execute(text("SELECT score_total FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one()
    assert payloads and all(payload == "{}" for payload in payloads)
    assert score is not None


def test_a_hold_placed_after_the_request_wins_and_closes_the_job(client: TestClient) -> None:
    email = f"late-hold-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 200
    assert drain_deletions() == 0
    with get_migration_engine().begin() as connection:
        status = connection.execute(text("SELECT status FROM candidates WHERE id = :id"), {"id": candidate_id}).scalar_one()
        open_jobs = connection.execute(
            text(
                """
                SELECT count(*) FROM outbox_messages
                WHERE event_type = 'candidate.deletion_requested' AND payload ->> 'candidateId' = :id
                  AND published_at IS NULL AND dead_lettered_at IS NULL
                """
            ),
            {"id": candidate_id},
        ).scalar_one()
        skipped = connection.execute(
            text("SELECT count(*) FROM audit_events WHERE action = 'candidate.deletion_skipped' AND resource_id = :id"),
            {"id": candidate_id},
        ).scalar_one()
    assert status == "invited"
    assert open_jobs == 0
    assert skipped == 1
    assert email in _emails(client, email)


def test_a_failing_deletion_backs_off_instead_of_dead_lettering(client: TestClient, monkeypatch) -> None:
    from skillforge.candidates import deletion

    candidate_id = _invite(client, f"retry-{uuid4().hex[:8]}@example.test")
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202

    def broken(*args, **kwargs):
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(deletion, "perform_deletion", broken)
    assert drain_deletions() == 0
    assert drain_deletions() == 0
    with get_migration_engine().begin() as connection:
        job = (
            connection.execute(
                text(
                    """
                    SELECT attempts, available_at > now() AS waiting, dead_lettered_at
                    FROM outbox_messages
                    WHERE event_type = 'candidate.deletion_requested' AND payload ->> 'candidateId' = :id
                    """
                ),
                {"id": candidate_id},
            )
            .mappings()
            .one()
        )
    assert job["attempts"] == 1
    assert job["waiting"] is True
    assert job["dead_lettered_at"] is None
    monkeypatch.undo()
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE outbox_messages SET available_at = now() WHERE payload ->> 'candidateId' = :id"),
            {"id": candidate_id},
        )
    assert drain_deletions() == 1


def test_retention_does_not_sweep_a_candidate_never_assigned(client: TestClient, retention_sweep) -> None:
    login(client, "recruiter@acme.test")
    email = f"profile-only-{uuid4().hex[:8]}@example.test"
    created = client.post("/api/v1/candidates", json={"email": email, "displayName": "Profile only"})
    assert created.status_code in (200, 201), created.text
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET created_at = now() - interval '400 days' WHERE email = :email"),
            {"email": email},
        )
    sweep_retention()
    with get_migration_engine().begin() as connection:
        status = connection.execute(text("SELECT status FROM candidates WHERE email = :email"), {"email": email}).scalar_one()
    assert status not in {"deletion_pending", "deleted"}


def test_an_unused_invitation_cannot_be_redeemed_after_deletion(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"unused-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Unused",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Unused", "durationSeconds": 1800, **_window()})
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": f"unused-{uuid4().hex[:8]}@example.test"}).json()
    with get_migration_engine().begin() as connection:
        candidate_id = str(connection.execute(text("SELECT candidate_id FROM assignments WHERE id = :id"), {"id": invited["assignmentId"]}).scalar_one())
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 202
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    assert client.post("/api/v1/invitations:redeem", json={"token": invited["token"]}).status_code == 404
    assert drain_deletions() == 1
    assert client.post("/api/v1/invitations:redeem", json={"token": invited["token"]}).status_code == 404


def test_an_organization_that_has_not_activated_deletion_is_never_swept(client: TestClient) -> None:
    email = f"sweep-off-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET retention_delete_at = now() - interval '1 day' WHERE id = :id"),
            {"id": candidate_id},
        )
        active = connection.execute(text("SELECT retention_auto_delete FROM organizations WHERE slug = 'acme'")).scalar_one()
    assert active is False
    assert sweep_retention() == 0
    # A period alone, without activation, still deletes nothing.
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE organizations SET retention_days = 1 WHERE slug = 'acme'"))
    assert sweep_retention() == 0
    with get_migration_engine().begin() as connection:
        status = connection.execute(text("SELECT status FROM candidates WHERE id = :id"), {"id": candidate_id}).scalar_one()
    assert status not in {"deletion_pending", "deleted"}


def test_deactivating_stops_the_sweep_for_that_organization_only(client: TestClient, retention_sweep) -> None:
    email = f"sweep-stop-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    join_organization("admin@acme.test", "globex", "organization_administrator")
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET retention_delete_at = now() - interval '1 day' WHERE id = :id"),
            {"id": candidate_id},
        )
        connection.execute(text("UPDATE organizations SET retention_auto_delete = false WHERE slug = 'acme'"))
        connection.execute(text("UPDATE organizations SET retention_days = 1, retention_auto_delete = true WHERE slug = 'globex'"))
    assert sweep_retention() == 0
    assert email in _emails(client, email)


def test_asking_again_after_a_dead_lettered_deletion_queues_a_fresh_job(client: TestClient, monkeypatch) -> None:
    import io
    import json
    import logging

    from skillforge.candidates import deletion
    from skillforge.logs import JsonFormatter

    email = f"dead-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    login(client, "admin@acme.test")
    first = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert first.status_code == 202
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE outbox_messages SET attempts = :attempts WHERE id = :id"),
            {"attempts": MAX_ATTEMPTS - 1, "id": first.json()["jobId"]},
        )

    def broken(*args, **kwargs):
        raise RuntimeError(f"storage unavailable for {email}")

    monkeypatch.setattr(deletion, "perform_deletion", broken)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("worker"))
    logging.getLogger().addHandler(handler)
    try:
        assert drain_deletions() == 0
    finally:
        logging.getLogger().removeHandler(handler)
    monkeypatch.undo()
    failure = next(json.loads(line) for line in stream.getvalue().splitlines() if "outbox message failed" in line)
    assert failure["dead_lettered"] is True
    assert failure["event_type"] == "candidate.deletion_requested"
    assert email not in stream.getvalue()
    assert drain_deletions() == 0
    assert email in _emails(client, email)

    again = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert again.status_code == 202, again.text
    assert again.json()["jobId"] != first.json()["jobId"]
    assert drain_deletions() == 1
    assert _emails(client, email) == []
    with get_migration_engine().begin() as connection:
        sources = (
            connection.execute(
                text(
                    """
                    SELECT metadata ->> 'source' FROM audit_events
                    WHERE action = 'candidate.deletion_requested' AND resource_id = :id
                    ORDER BY seq
                    """
                ),
                {"id": candidate_id},
            )
            .scalars()
            .all()
        )
    assert sources == ["request", "retry"]


def test_the_migration_collapses_duplicate_erasure_events(client: TestClient) -> None:
    # A later migration cannot be downgraded, so exercise 0021's collapse step directly: the same SQL the
    # migration runs before it creates the unique index, against duplicates written with the index dropped.
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0021_candidate_deletion.py"
    spec = importlib.util.spec_from_file_location("migration_0021", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with get_migration_engine().begin() as connection:
        organization_id = connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()
    subject = uuid4()
    with get_migration_engine().begin() as connection:
        connection.execute(text("DROP INDEX erasure_events_subject_uidx"))
        for offset in (0, 1):
            connection.execute(
                text(
                    """
                    INSERT INTO erasure_events (id, organization_id, subject_id, erased_at)
                    VALUES (:id, :organization_id, :subject_id, now() + make_interval(secs => :offset))
                    """
                ),
                {"id": uuid4(), "organization_id": organization_id, "subject_id": subject, "offset": offset},
            )
        connection.execute(text(migration.COLLAPSE_DUPLICATE_ERASURES))
        connection.execute(text("CREATE UNIQUE INDEX erasure_events_subject_uidx ON erasure_events (organization_id, subject_id)"))
        count = connection.execute(text("SELECT count(*) FROM erasure_events WHERE subject_id = :id"), {"id": subject}).scalar_one()
    assert count == 1
