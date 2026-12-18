import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from skillforge.db import get_migration_engine, session_factory
from skillforge.main import app
from skillforge.services import seed


@pytest.fixture(scope="session", autouse=True)
def migrated() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def reset_database(migrated: None) -> None:
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("TRUNCATE TABLE users, organizations, permissions, roles RESTART IDENTITY CASCADE")
        )
    session = session_factory()()
    seed(session)
    session.commit()
    session.close()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, email: str) -> TestClient:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    response = client.post("/api/v1/auth/dev-login", json={"email": email})
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.cookies["sf_csrf"]
    return client
