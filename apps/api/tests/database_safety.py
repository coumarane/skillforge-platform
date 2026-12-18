"""Test-only guards. No caller-supplied database URL is accepted."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection, make_url


@dataclass(frozen=True)
class Target:
    url: str
    system_identifier: str


def require_container_mode(mode: str | None) -> None:
    if mode != "container":
        raise RuntimeError("integration tests require SKILLFORGE_TEST_DATABASE=container; external databases are forbidden")


def verify_connection(connection: Connection, target: Target) -> None:
    """Verify connected server, database and login before destructive SQL."""
    if connection.engine.url != make_url(target.url):
        raise RuntimeError("test database URL changed")
    row = connection.execute(text("SELECT current_database(), current_user, system_identifier::text FROM pg_control_system()")).one()
    expected = make_url(target.url)
    if tuple(row) != (expected.database, expected.username, target.system_identifier):
        raise RuntimeError("connected database identity does not match the disposable instance")
