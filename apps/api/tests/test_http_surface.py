import pytest
from fastapi.testclient import TestClient

from skillforge.config import get_settings
from skillforge.main import app, cors_origins, create_app


def test_cors_refuses_wildcard_with_credentials():
    with pytest.raises(RuntimeError, match="CORS refuses"):
        cors_origins("https://app.example.test,*")


def test_local_docs_are_available():
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200
        assert client.get("/openapi.json").status_code == 200


def test_docs_are_disabled_outside_local(monkeypatch):
    monkeypatch.setenv("SKILLFORGE_ENV", "production")
    monkeypatch.setenv("SKILLFORGE_SESSION_SECRET", "x" * 32)
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", "postgresql+psycopg://ledger@ledger.internal/skillforge_erasure_ledger")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            assert client.get("/docs").status_code == 404
            assert client.get("/redoc").status_code == 404
            assert client.get("/openapi.json").status_code == 404
    finally:
        get_settings.cache_clear()


def test_cors_allows_configured_origin_and_listed_headers():
    with TestClient(app) as client:
        response = client.options(
            "/health",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token,idempotency-key,x-correlation-id",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        allowed = {item.strip().lower() for item in response.headers["access-control-allow-headers"].split(",")}
        assert {"content-type", "x-csrf-token", "idempotency-key", "x-correlation-id"} <= allowed
        methods = {item.strip().upper() for item in response.headers["access-control-allow-methods"].split(",")}
        assert {"GET", "POST", "PUT", "PATCH", "DELETE"} <= methods
