from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.audit.service import audit, verify_chain
from skillforge.db import apply_context, get_migration_engine, session_factory


def _org_id(slug: str = "acme") -> UUID:
    with get_migration_engine().begin() as connection:
        return connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one()


def test_auditor_lists_and_verifies_the_organization_chain(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    client.post("/api/v1/candidates", json={"email": "audit-list@example.test", "displayName": "Listed"})
    login(client, "auditor@acme.test")
    listed = client.get("/api/v1/audit-events")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["data"]
    assert {"id", "seq", "occurredAt", "actor", "action", "resourceType", "resourceId", "correlationId", "metadata"} <= set(body["data"][0])
    verified = client.post("/api/v1/audit-events:verify", json={})
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified"] is True
    assert "correctOptionIds" not in listed.text
    assert "audit-list@example.test" not in listed.text


def test_another_organization_cannot_see_audit_events(client: TestClient) -> None:
    login(client, "auditor@acme.test")
    acme = client.get("/api/v1/audit-events").json()["data"]
    join_organization("author@acme.test", "globex", "auditor")
    login(client, "author@acme.test")
    globex = _org_id("globex")
    assert client.post("/api/v1/me/organization", json={"organizationId": str(globex)}).status_code == 200
    listed = client.get("/api/v1/audit-events")
    assert listed.status_code == 200
    acme_ids = {row["id"] for row in acme}
    assert acme_ids.isdisjoint({row["id"] for row in listed.json()["data"]})


def test_application_role_cannot_update_or_delete_audit_rows(client: TestClient) -> None:
    login(client, "auditor@acme.test")
    factory = session_factory()
    with factory() as session:
        apply_context(session, organization_id=str(_org_id()), user_id=None, candidate_id=None, platform_admin=False)
        for statement in ("UPDATE audit_events SET action = 'tampered'", "DELETE FROM audit_events"):
            try:
                session.execute(text(statement))
                session.commit()
                raise AssertionError(statement)
            except Exception:
                session.rollback()


def test_a_tampered_hash_fails_verification(client: TestClient) -> None:
    login(client, "auditor@acme.test")
    organization_id = _org_id()
    with get_migration_engine().begin() as connection:
        connection.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_immutable"))
        connection.execute(
            text("UPDATE audit_events SET action = 'tampered' WHERE organization_id = :organization_id AND seq = 1"),
            {"organization_id": organization_id},
        )
        connection.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_immutable"))
    verified = client.post("/api/v1/audit-events:verify", json={})
    assert verified.status_code == 200, verified.text
    body = verified.json()
    assert body["verified"] is False
    assert body["firstFailure"]["seq"] == 1


def test_concurrent_audit_writes_do_not_fork_the_chain(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _org_id()

    def write(index: int) -> None:
        factory = session_factory()
        with factory() as session:
            apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=False)
            audit(
                session,
                organization_id=organization_id,
                actor_user_id=None,
                action="challenge.draft",
                resource_type="challenge_version",
                resource_id=str(index),
                correlation_id=f"concurrent-{index}",
            )
            session.commit()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(20)))
    factory = session_factory()
    with factory() as session:
        apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=False)
        result = verify_chain(session, organization_id=organization_id)
        seqs = [row[0] for row in session.execute(text("SELECT seq FROM audit_events ORDER BY seq")).all()]
    assert result["verified"] is True
    assert seqs == list(range(1, len(seqs) + 1))
