from pathlib import Path

from fastapi.testclient import TestClient

from skillforge.main import app
from skillforge.validation import json_pointer


def test_json_pointer_skips_the_body_prefix() -> None:
    assert json_pointer(("body", "options", 0, "markdown")) == "/options/0/markdown"
    assert json_pointer(("path", "attempt_id")) == "/attempt_id"


def test_handlers_do_not_take_untyped_bodies() -> None:
    source = Path(__file__).resolve().parents[1] / "src" / "skillforge" / "main.py"
    text = source.read_text()
    assert "body: dict" not in text.replace("body: dict, compute", "")


def test_malformed_public_bodies_return_a_validation_problem() -> None:
    client = TestClient(app)
    for path in ("/api/v1/auth/dev-login", "/api/v1/invitations:redeem"):
        response = client.post(path, json={})
        assert response.status_code == 422, response.text
        body = response.json()
        assert body["type"] == "urn:skillforge:problem:validation"
        assert body["errors"]
        assert all("field" in item and "code" in item and "message" in item for item in body["errors"])
        leaked = client.post("/api/v1/invitations:redeem", json={"token": {"secret": "raw-invitation-token"}})
        assert leaked.status_code == 422, leaked.text
        assert "raw-invitation-token" not in leaked.text
