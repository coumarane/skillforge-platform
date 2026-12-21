import os
import secrets
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from tests.database_safety import Target, require_container_mode, verify_connection


@pytest.fixture(scope="session", autouse=True)
def disposable_database() -> Iterator[Target]:
    require_container_mode(os.environ.get("SKILLFORGE_TEST_DATABASE"))
    from testcontainers.core.container import DockerContainer
    from testcontainers.postgres import PostgresContainer

    from skillforge import db
    from skillforge.config import get_settings

    session_id = uuid4().hex
    password = secrets.token_hex(24)
    container = PostgresContainer("postgres:17.6", username="sf_test", password=password, dbname="sf_" + session_id, driver="psycopg")
    container.with_kwargs(labels={"skillforge.test-session": session_id})
    container.with_bind_ports(5432, ("127.0.0.1", None))
    valkey = DockerContainer("valkey/valkey:8.1.4")
    valkey.with_kwargs(labels={"skillforge.test-session": session_id})
    valkey.with_bind_ports(6379, ("127.0.0.1", None))
    minio_user = "sf" + secrets.token_hex(4)
    minio_password = secrets.token_hex(16)
    # Official minio/minio tags are no longer anonymously pullable. Chainguard rebuilds MinIO
    # from source; the digest pins the image used by this suite.
    minio_image = os.environ.get(
        "SKILLFORGE_DEV_MINIO_IMAGE",
        "cgr.dev/chainguard/minio@sha256:a9e0dbb756a51d4fdbf529f1b8918ef497578517cb964d9a1c57ab7978dacd4a",
    )
    minio = DockerContainer(minio_image)
    minio.with_kwargs(labels={"skillforge.test-session": session_id}, tmpfs={"/data": "rw,mode=1777"})
    minio.with_env("MINIO_ROOT_USER", minio_user)
    minio.with_env("MINIO_ROOT_PASSWORD", minio_password)
    minio.with_command("server /data")
    minio.with_bind_ports(9000, ("127.0.0.1", None))
    mailpit = DockerContainer("axllent/mailpit:v1.27.7")
    mailpit.with_kwargs(labels={"skillforge.test-session": session_id})
    mailpit.with_bind_ports(1025, ("127.0.0.1", None))
    mailpit.with_bind_ports(8025, ("127.0.0.1", None))
    previous = {
        key: os.environ.get(key)
        for key in (
            "DATABASE_URL",
            "MIGRATION_DATABASE_URL",
            "SKILLFORGE_EXECUTION_ENABLED",
            "SKILLFORGE_DEV_LOGIN",
            "REDIS_URL",
            "SKILLFORGE_S3_ENDPOINT",
            "SKILLFORGE_S3_ACCESS_KEY",
            "SKILLFORGE_S3_SECRET_KEY",
            "SKILLFORGE_SMTP_HOST",
            "SKILLFORGE_SMTP_PORT",
            "SKILLFORGE_SESSION_SECRET",
            "SKILLFORGE_MAILPIT_API",
            "SKILLFORGE_TEST_POSTGRES_CONTAINER",
        )
    }
    try:
        with container, valkey, minio, mailpit:
            wrapped = container.get_wrapped_container()
            wrapped.reload()
            if wrapped.labels.get("skillforge.test-session") != session_id:
                raise RuntimeError("container ownership mismatch")
            bindings = wrapped.attrs["NetworkSettings"]["Ports"]["5432/tcp"]
            if len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1":
                raise RuntimeError("test container must have one loopback-only port")
            url = URL.create(
                "postgresql+psycopg", username="sf_test", password=password, host="127.0.0.1", port=int(bindings[0]["HostPort"]), database="sf_" + session_id
            )
            migration_url = url.render_as_string(hide_password=False)
            engine = create_engine(url)
            with engine.connect() as connection:
                identifier = connection.execute(text("SELECT system_identifier::text FROM pg_control_system()")).scalar_one()
                target = Target(migration_url, identifier)
                verify_connection(connection, target)
            engine.dispose()
            os.environ["MIGRATION_DATABASE_URL"] = migration_url
            # The backup and restore test runs pg_dump and pg_restore inside this container (issue #248).
            os.environ["SKILLFORGE_TEST_POSTGRES_CONTAINER"] = wrapped.id
            os.environ["SKILLFORGE_EXECUTION_ENABLED"] = "false"
            # Dev login is off by default; the API flow tests opt in explicitly.
            os.environ["SKILLFORGE_DEV_LOGIN"] = "true"
            valkey_wrapped = valkey.get_wrapped_container()
            valkey_wrapped.reload()
            if valkey_wrapped.labels.get("skillforge.test-session") != session_id:
                raise RuntimeError("valkey container ownership mismatch")
            valkey_bindings = valkey_wrapped.attrs["NetworkSettings"]["Ports"]["6379/tcp"]
            if len(valkey_bindings) != 1 or valkey_bindings[0]["HostIp"] != "127.0.0.1":
                raise RuntimeError("valkey test container must have one loopback-only port")
            os.environ["REDIS_URL"] = f"redis://127.0.0.1:{valkey_bindings[0]['HostPort']}/0"
            minio_wrapped = minio.get_wrapped_container()
            minio_wrapped.reload()
            if minio_wrapped.labels.get("skillforge.test-session") != session_id:
                raise RuntimeError("minio container ownership mismatch")
            minio_bindings = minio_wrapped.attrs["NetworkSettings"]["Ports"]["9000/tcp"]
            if len(minio_bindings) != 1 or minio_bindings[0]["HostIp"] != "127.0.0.1":
                raise RuntimeError("minio test container must have one loopback-only port")
            os.environ["SKILLFORGE_S3_ENDPOINT"] = f"http://127.0.0.1:{minio_bindings[0]['HostPort']}"
            os.environ["SKILLFORGE_S3_ACCESS_KEY"] = minio_user
            os.environ["SKILLFORGE_S3_SECRET_KEY"] = minio_password
            ready = False
            for _ in range(40):
                try:
                    with urllib.request.urlopen(os.environ["SKILLFORGE_S3_ENDPOINT"] + "/minio/health/live", timeout=1) as response:
                        if response.status == 200:
                            ready = True
                            break
                except (urllib.error.URLError, TimeoutError, ConnectionError):
                    time.sleep(0.25)
            if not ready:
                raise RuntimeError("minio test container did not become ready")
            mailpit_wrapped = mailpit.get_wrapped_container()
            mailpit_wrapped.reload()
            if mailpit_wrapped.labels.get("skillforge.test-session") != session_id:
                raise RuntimeError("mailpit container ownership mismatch")
            smtp_bindings = mailpit_wrapped.attrs["NetworkSettings"]["Ports"]["1025/tcp"]
            api_bindings = mailpit_wrapped.attrs["NetworkSettings"]["Ports"]["8025/tcp"]
            if len(smtp_bindings) != 1 or smtp_bindings[0]["HostIp"] != "127.0.0.1":
                raise RuntimeError("mailpit smtp port must be loopback-only")
            if len(api_bindings) != 1 or api_bindings[0]["HostIp"] != "127.0.0.1":
                raise RuntimeError("mailpit api port must be loopback-only")
            os.environ["SKILLFORGE_SMTP_HOST"] = "127.0.0.1"
            os.environ["SKILLFORGE_SMTP_PORT"] = str(smtp_bindings[0]["HostPort"])
            os.environ["SKILLFORGE_SESSION_SECRET"] = secrets.token_hex(24)
            os.environ["SKILLFORGE_MAILPIT_API"] = f"http://127.0.0.1:{api_bindings[0]['HostPort']}"
            mailpit_ready = False
            for _ in range(40):
                try:
                    with urllib.request.urlopen(os.environ["SKILLFORGE_MAILPIT_API"] + "/api/v1/info", timeout=1) as response:
                        if response.status == 200:
                            mailpit_ready = True
                            break
                except (urllib.error.URLError, TimeoutError, ConnectionError):
                    time.sleep(0.25)
            if not mailpit_ready:
                raise RuntimeError("mailpit test container did not become ready")
            get_settings.cache_clear()
            from skillforge.challenges.storage import reset_client as reset_storage
            from skillforge.rate_limit import reset_client

            reset_client()
            reset_storage()
            db._engine = None
            db._session_factory = None
            command.upgrade(Config("alembic.ini"), "head")
            app_password = secrets.token_hex(24)
            db.set_application_role_password(app_password)
            os.environ["DATABASE_URL"] = url.set(username="skillforge_app", password=app_password).render_as_string(hide_password=False)
            get_settings.cache_clear()
            db._engine = None
            db._session_factory = None
            with db.get_engine().connect() as connection:
                role = connection.execute(text("SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user")).one()
                assert tuple(role) == (False, False, False, False)
                assert connection.execute(text("SELECT current_user")).scalar_one() == "skillforge_app"
            yield target
    finally:
        if db._engine is not None:
            db._engine.dispose()
        db._engine = None
        db._session_factory = None
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()
        from skillforge.challenges.storage import reset_client as reset_storage
        from skillforge.rate_limit import reset_client

        reset_client()
        reset_storage()


@pytest.fixture(autouse=True)
def reset_database(disposable_database: Target) -> None:
    from skillforge.db import get_migration_engine, session_factory
    from skillforge.services import seed

    engine = get_migration_engine()
    try:
        with engine.begin() as connection:
            verify_connection(connection, disposable_database)
            connection.execute(
                text(
                    """
                    TRUNCATE TABLE
                      users, organizations, permissions, roles,
                      outbox_messages, notifications, idempotency_keys, erasure_events
                    RESTART IDENTITY CASCADE
                    """
                )
            )
    finally:
        engine.dispose()
    with session_factory()() as session:
        seed(session)
        session.commit()
    from skillforge.rate_limit import _client

    _client().flushdb()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from skillforge.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def mailpit_api() -> str:
    return os.environ["SKILLFORGE_MAILPIT_API"]


SUBJECT = "4f1d6c1e-0000-4000-8000-000000000001"


@pytest.fixture
def fake(monkeypatch):
    """An in-process OIDC provider; recruiter@acme.test is rebound to its subject."""
    from tests.oidc_fake import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeProvider

    from skillforge import identity
    from skillforge.config import get_settings
    from skillforge.db import get_migration_engine

    redirect_uri = "http://testserver/api/v1/auth/callback"
    provider = FakeProvider()
    monkeypatch.setattr(identity, "http_client", provider.client_factory())
    monkeypatch.setenv("OIDC_ISSUER_URL", ISSUER)
    monkeypatch.setenv("OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setenv("OIDC_REDIRECT_URI", redirect_uri)
    get_settings.cache_clear()
    identity.reset_provider()
    with get_migration_engine().begin() as connection:
        # issuer and subject are immutable, so the fixture binds a new user row instead of rewriting identity.
        previous = connection.execute(text("SELECT id, display_name FROM users WHERE email = 'recruiter@acme.test'")).mappings().one()
        replacement = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, 'recruiter@acme.test', :display_name)
                """
            ),
            {"id": replacement, "issuer": ISSUER, "subject": SUBJECT, "display_name": previous["display_name"]},
        )
        connection.execute(
            text("UPDATE organization_memberships SET user_id = :new WHERE user_id = :old"),
            {"new": replacement, "old": previous["id"]},
        )
        connection.execute(
            text("UPDATE sessions SET user_id = :new WHERE user_id = :old"),
            {"new": replacement, "old": previous["id"]},
        )
        connection.execute(
            text("UPDATE users SET email = NULL WHERE id = :id"),
            {"id": previous["id"]},
        )
    yield provider
    get_settings.cache_clear()
    identity.reset_provider()
