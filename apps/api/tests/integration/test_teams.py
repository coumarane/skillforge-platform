from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _membership_id(email: str, slug: str = "acme") -> str:
    with get_migration_engine().begin() as connection:
        return str(
            connection.execute(
                text(
                    """
                    SELECT m.id FROM organization_memberships m
                    JOIN users u ON u.id = m.user_id
                    JOIN organizations o ON o.id = m.organization_id
                    WHERE u.email = :email AND o.slug = :slug
                    """
                ),
                {"email": email, "slug": slug},
            ).scalar_one()
        )


def test_administrator_creates_a_team_and_adds_an_organization_member(client: TestClient) -> None:
    login(client, "admin@acme.test")
    created = client.post("/api/v1/teams", json={"name": "Interview panel"})
    assert created.status_code == 201, created.text
    team_id = created.json()["id"]
    added = client.post(f"/api/v1/teams/{team_id}/members", json={"membershipId": _membership_id("interviewer@acme.test")})
    assert added.status_code == 200, added.text
    assert added.json()["members"][0]["displayName"] == "Ivy Interviewer"
    listed = client.get("/api/v1/teams")
    assert listed.status_code == 200
    assert any(row["id"] == team_id for row in listed.json()["data"])
    fetched = client.get(f"/api/v1/teams/{team_id}")
    assert fetched.status_code == 200
    assert fetched.json()["members"][0]["membershipId"] == _membership_id("interviewer@acme.test")


def test_member_of_another_organization_cannot_be_added(client: TestClient) -> None:
    join_organization("author@acme.test", "globex", "organization_administrator")
    login(client, "admin@acme.test")
    created = client.post("/api/v1/teams", json={"name": f"Acme {uuid4().hex[:8]}"})
    team_id = created.json()["id"]
    foreign = _membership_id("author@acme.test", "globex")
    refused = client.post(f"/api/v1/teams/{team_id}/members", json={"membershipId": foreign})
    assert refused.status_code == 404
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": _organization_id("globex")}).status_code == 200
    hidden = client.get(f"/api/v1/teams/{team_id}")
    assert hidden.status_code == 404


def _organization_id(slug: str) -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())
