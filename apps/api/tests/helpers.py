from fastapi.testclient import TestClient


def login(client: TestClient, email: str) -> TestClient:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    response = client.post("/api/v1/auth/dev-login", json={"email": email})
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.cookies["sf_csrf"]
    return client
