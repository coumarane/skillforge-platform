from fastapi.testclient import TestClient
from sqlalchemy import text

from skillforge.db import get_migration_engine


def drain_evaluations() -> int:
    from skillforge.evaluation.dispatch import dispatch_evaluations

    return dispatch_evaluations()


def drain_deletions() -> int:
    from skillforge.candidates.deletion import dispatch_deletions

    return dispatch_deletions()


def login(client: TestClient, email: str) -> TestClient:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    response = client.post("/api/v1/auth/dev-login", json={"email": email})
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.cookies["sf_csrf"]
    return client


def join_organization(email: str, slug: str, role: str, *, membership_status: str = "active", organization_status: str = "active") -> str:
    """Give an existing seeded user a membership in organization `slug` (created if needed). Returns the organization id."""
    with get_migration_engine().begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO organizations (id, slug, name, status)
                VALUES (gen_random_uuid(), :slug, initcap(:slug), :status)
                ON CONFLICT (slug) DO NOTHING
                """
            ),
            {"slug": slug, "status": organization_status},
        )
        organization_id = connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one()
        user_id = connection.execute(text("SELECT id FROM users WHERE email = :email"), {"email": email}).scalar_one()
        membership_id = connection.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (gen_random_uuid(), :organization_id, :user_id, :status)
                RETURNING id
                """
            ),
            {"organization_id": organization_id, "user_id": user_id, "status": membership_status},
        ).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                SELECT :membership_id, id, :organization_id FROM roles WHERE key = :role
                """
            ),
            {"membership_id": membership_id, "organization_id": organization_id, "role": role},
        )
    return str(organization_id)
