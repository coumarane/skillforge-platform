"""Local demo seed: an extra per-user administrator (issue #259)."""

import pytest
from sqlalchemy import text

from skillforge.db import get_migration_engine, session_factory
from skillforge.services import seed

ISSUER = "http://127.0.0.1:1/realms/skillforge"
SUBJECT = "6b7f1a2c-0000-4000-8000-000000000259"
EMAIL = "owner@example.test"


def _memberships(email: str) -> list[tuple[str, str]]:
    with get_migration_engine().begin() as connection:
        return [
            (row.slug, row.key)
            for row in connection.execute(
                text(
                    """
                    SELECT o.slug, r.key
                    FROM users u
                    JOIN organization_memberships m ON m.user_id = u.id
                    JOIN organizations o ON o.id = m.organization_id
                    JOIN membership_roles mr ON mr.membership_id = m.id
                    JOIN roles r ON r.id = mr.role_id
                    WHERE u.email = :email
                    """
                ),
                {"email": email},
            )
        ]


def test_extra_administrator_is_linked_by_subject_and_administers_acme_only() -> None:
    with session_factory()() as session:
        seeded = seed(session, {EMAIL: (ISSUER, SUBJECT)}, administrators=[(EMAIL, "Owner Person")])
        session.commit()
    assert EMAIL in seeded["users"]
    assert _memberships(EMAIL) == [("acme", "organization_administrator")]
    with get_migration_engine().begin() as connection:
        user = connection.execute(text("SELECT issuer, subject, display_name FROM users WHERE email = :email"), {"email": EMAIL}).one()
        platform = connection.execute(
            text("SELECT count(*) FROM platform_administrators p JOIN users u ON u.id = p.user_id WHERE u.email = :email"),
            {"email": EMAIL},
        ).scalar_one()
    assert (user.issuer, user.subject, user.display_name) == (ISSUER, SUBJECT, "Owner Person")
    assert platform == 0


def test_seeding_again_is_idempotent() -> None:
    for _ in range(2):
        with session_factory()() as session:
            seed(session, {EMAIL: (ISSUER, SUBJECT)}, administrators=[(EMAIL, "Owner Person")])
            session.commit()
    assert _memberships(EMAIL) == [("acme", "organization_administrator")]


def test_an_administrator_without_an_identity_is_refused() -> None:
    with session_factory()() as session, pytest.raises(ValueError, match="identity"):
        seed(session, {}, administrators=[(EMAIL, "Owner Person")])
    assert _memberships(EMAIL) == []
