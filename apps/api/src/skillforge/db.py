from collections.abc import Iterator

from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from skillforge.config import get_settings

_engine = None
_session_factory = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    return _engine


def get_migration_engine():
    return create_engine(get_settings().migration_database_url, pool_pre_ping=True)


def set_application_role_password(password: str) -> None:
    """Set the application role password from operator or local configuration. Never from a migration."""
    if not password:
        raise RuntimeError("application role password is required")
    engine = get_migration_engine()
    try:
        with engine.connect() as connection:
            raw = connection.connection.dbapi_connection
            with raw.cursor() as cursor:
                cursor.execute(sql.SQL("ALTER ROLE skillforge_app PASSWORD {}").format(sql.Literal(password)))
            raw.commit()
    finally:
        engine.dispose()


def session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _session_factory


def get_session() -> Iterator[Session]:
    session = session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def apply_context(
    session: Session,
    *,
    organization_id: str | None,
    user_id: str | None,
    candidate_id: str | None,
    platform_admin: bool,
    break_glass: bool = False,
) -> None:
    values = {
        "app.current_organization_id": organization_id or "",
        "app.current_user_id": user_id or "",
        "app.current_candidate_id": candidate_id or "",
        "app.candidate_scope": "on" if candidate_id else "off",
        "app.platform_admin": "on" if platform_admin else "off",
        "app.break_glass": "on" if break_glass else "off",
    }
    for key, value in values.items():
        session.execute(text("SELECT set_config(:key, :value, true)"), {"key": key, "value": value})
