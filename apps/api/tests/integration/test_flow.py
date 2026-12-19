from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.db import get_engine, get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient, slug: str, correct: str = "a") -> str:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "beginner",
            "options": [
                {"id": "a", "markdown": "A primary key identifies a row."},
                {"id": "b", "markdown": "A primary key may be null."},
            ],
            "correctOptionIds": [correct],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    return version_id


def test_objective_attempt_scores_on_the_server_and_hides_the_key(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "pk-null")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
    )
    assert invited.status_code == 200, invited.text
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    replay = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert replay.status_code == 404

    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}")
    assert view.status_code == 200, view.text
    body = view.json()
    assert "correctOptionIds" not in view.text
    item_id = body["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": body["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    stale = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "b"}, "draftVersion": body["items"][0]["draftVersion"]},
    )
    assert stale.status_code == 409
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["state"] == "submitted"
    assert "scoreTotal" not in submitted.json()
    drain_evaluations()
    again = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert again.json()["replayed"] is True

    login(client, "recruiter@acme.test")
    report = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert report.status_code == 200, report.text
    assert "person is responsible" in report.json()["snapshot"]["statement"]

    client.cookies.clear()
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    client.cookies.set("sf_session", redeemed.cookies["sf_session"])
    own = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert own.status_code == 200


def test_manual_score_blocks_publication(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "incident-writeup",
            "type": "free_text",
            "title": "Incident write-up",
            "instructionsMarkdown": "Describe what you would check first.",
            "rubricMax": "5",
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Interview", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "grace.hopper@example.test", "displayName": "Grace"},
    )
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item_id = view["items"][0]["id"]
    client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"text": "I would check recent deploys and error rates."}, "draftVersion": 1},
    )
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    login(client, "recruiter@acme.test")
    blocked = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert blocked.status_code == 409
    login(client, "interviewer@acme.test")
    review = client.post(
        "/api/v1/manual-reviews",
        json={"attemptId": attempt_id, "itemId": item_id, "score": "4", "comments": "Clear first checks."},
    )
    assert review.status_code == 200, review.text
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text


def test_cross_tenant_attempt_is_hidden(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "tenant-a")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "A", "durationSeconds": 600, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "one@example.test", "displayName": "One"},
    )
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    attempt_id = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]}).json()["attemptId"]

    with get_migration_engine().begin() as connection:
        org_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        user_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        role_id = connection.execute(text("SELECT id FROM roles WHERE key = 'recruiter'")).scalar_one()
        connection.execute(
            text("INSERT INTO organizations (id, slug, name, status) VALUES (:id, 'other', 'Other', 'active')"),
            {"id": org_id},
        )
        connection.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, 'https://local.skillforge', 'other@acme.test', 'other@acme.test', 'Other')
                """
            ),
            {"id": user_id},
        )
        membership_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                """
            ),
            {"id": membership_id, "organization_id": org_id, "user_id": user_id},
        )
        connection.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                VALUES (:membership_id, :role_id, :organization_id)
                """
            ),
            {"membership_id": membership_id, "role_id": role_id, "organization_id": org_id},
        )

    login(client, "other@acme.test")
    hidden = client.get(f"/api/v1/attempts/{attempt_id}")
    assert hidden.status_code == 404
    login(client, "auditor@acme.test")
    denied = client.get(f"/api/v1/attempts/{attempt_id}")
    assert denied.status_code == 403


def test_server_deadline_rejects_a_late_submit(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "timed")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Timed", "durationSeconds": 600, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "late@example.test", "displayName": "Late"},
    )
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    attempt_id = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]}).json()["attemptId"]
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE attempts SET server_deadline_at = now() - interval '1 minute' WHERE id = :id"),
            {"id": UUID(attempt_id)},
        )
    late = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert late.status_code == 409
    assert late.json()["type"] == "urn:skillforge:problem:deadline-passed"
    with get_migration_engine().begin() as connection:
        state = connection.execute(text("SELECT state FROM attempts WHERE id = :id"), {"id": UUID(attempt_id)}).scalar_one()
    assert state == "expired"


def test_published_challenge_content_is_immutable(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "frozen")
    me = client.get("/api/v1/me").json()
    with get_engine().begin() as connection:
        connection.execute(
            text("SELECT set_config('app.current_organization_id', :org, true)"),
            {"org": me["organizationId"]},
        )
        connection.execute(text("SELECT set_config('app.candidate_scope', 'off', true)"))
        with pytest.raises(Exception, match="immutable"):
            connection.execute(
                text("UPDATE challenge_versions SET title = 'changed' WHERE id = :id"),
                {"id": UUID(version_id)},
            )


def test_execution_and_observation_fail_closed(client: TestClient) -> None:
    login(client, "author@acme.test")
    refused = client.post(
        "/api/v1/challenges",
        json={"slug": "linux-1", "type": "linux_troubleshooting", "title": "Disk full", "instructionsMarkdown": "Fix it."},
    )
    assert refused.status_code == 422
    version_id = _publish_choice(client, "obs")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Obs", "durationSeconds": 600, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "obs@example.test", "displayName": "Obs"},
    )
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    attempt_id = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]}).json()["attemptId"]
    missing = client.post(f"/api/v1/attempts/{attempt_id}/workspace", json={"spec": {}})
    assert missing.status_code == 404
    login(client, "interviewer@acme.test")
    closed = client.post(f"/api/v1/attempts/{attempt_id}:observe")
    assert closed.status_code == 409
    opened = client.post(f"/api/v1/attempts/{attempt_id}:observation", json={"enabled": True})
    assert opened.status_code == 200, opened.text
    watching = client.post(f"/api/v1/attempts/{attempt_id}:observe")
    assert watching.status_code == 200
    assert watching.json()["disclosed"] is True


def test_candidate_cannot_read_answer_keys_through_sql() -> None:
    with get_migration_engine().connect() as connection:
        organization_id = connection.execute(text("SELECT id::text FROM organizations WHERE slug = 'acme'")).scalar_one()
    with get_engine().begin() as connection:
        connection.execute(
            text("SELECT set_config('app.current_organization_id', :org, true)"),
            {"org": organization_id},
        )
        connection.execute(text("SELECT set_config('app.candidate_scope', 'on', true)"))
        connection.execute(text("SELECT set_config('app.current_candidate_id', gen_random_uuid()::text, true)"))
        count = connection.execute(text("SELECT count(*) FROM evaluation_criteria")).scalar_one()
    assert count == 0


def test_runtime_role_and_tenant_tables_are_restricted() -> None:
    with get_engine().connect() as connection:
        role = connection.execute(text("SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user")).one()
        assert tuple(role) == (False, False, False, False)
        assert connection.execute(text("SELECT current_user")).scalar_one() == "skillforge_app"
        tables = connection.execute(
            text("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid
            WHERE n.nspname = 'public' AND c.relkind = 'r'
              AND a.attname = 'organization_id' AND NOT a.attisdropped
        """)
        ).all()
        assert tables
        # Migration 0001 deliberately resolves global sessions before
        # tenant selection. An organization_id column alone does not make these
        # bootstrap tables tenant-owned (DATABASE_DESIGN section 3.6).
        missing = {name for name, enabled, forced in tables if not (enabled and forced)}
        assert missing == {"sessions"}, missing
        assert connection.execute(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid = 'organizations'::regclass")).scalar_one()
        for table in ("audit_events", "erasure_events"):
            for privilege in ("UPDATE", "DELETE", "TRUNCATE"):
                assert not connection.execute(
                    text("SELECT has_table_privilege(current_user, :table, :privilege)"), {"table": table, "privilege": privilege}
                ).scalar_one()
