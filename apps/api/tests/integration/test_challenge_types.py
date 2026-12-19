from fastapi.testclient import TestClient
from tests.helpers import login


def test_unknown_challenge_type_is_422(client: TestClient) -> None:
    login(client, "author@acme.test")
    response = client.post(
        "/api/v1/challenges",
        json={
            "slug": "unknown-type",
            "type": "not_a_type",
            "title": "Unknown",
            "instructionsMarkdown": "None.",
        },
    )
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["type"] == "urn:skillforge:problem:validation"
    assert body["errors"] == [{"field": "/type", "code": "unknown_type", "message": "unknown challenge type"}]
    assert "not_a_type" not in response.text


def test_workspace_type_stays_unregistered_while_execution_is_disabled(client: TestClient) -> None:
    login(client, "author@acme.test")
    response = client.post(
        "/api/v1/challenges",
        json={
            "slug": "needs-workspace",
            "type": "programming",
            "title": "Code",
            "instructionsMarkdown": "Write a function.",
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["errors"][0]["field"] == "/type"
