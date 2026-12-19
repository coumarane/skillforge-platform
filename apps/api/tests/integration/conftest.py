import os
import secrets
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
    previous = {
        key: os.environ.get(key) for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL", "SKILLFORGE_EXECUTION_ENABLED", "SKILLFORGE_DEV_LOGIN", "REDIS_URL")
    }
    try:
        with container, valkey:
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
            get_settings.cache_clear()
            from skillforge.rate_limit import reset_client

            reset_client()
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
        from skillforge.rate_limit import reset_client

        reset_client()


@pytest.fixture(autouse=True)
def reset_database(disposable_database: Target) -> None:
    from skillforge.db import get_migration_engine, session_factory
    from skillforge.services import seed

    engine = get_migration_engine()
    try:
        with engine.begin() as connection:
            verify_connection(connection, disposable_database)
            connection.execute(text("TRUNCATE TABLE users, organizations, permissions, roles RESTART IDENTITY CASCADE"))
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
