"""Organization-scoped challenge categories."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skillforge.errors import Conflict, NotFound
from skillforge.ids import uuid7
from skillforge.services import audit, require


def describe(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "parentId": str(row["parent_id"]) if row["parent_id"] else None,
    }


def list_categories(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "challenges.read")
    rows = session.execute(text("SELECT * FROM challenge_categories ORDER BY name, id")).mappings().all()
    return {"data": [describe(dict(row)) for row in rows]}


def create_category(
    session: Session,
    principal: dict[str, Any],
    *,
    name: str,
    parent_id: UUID | None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "challenges.write")
    if parent_id is not None:
        parent = session.execute(text("SELECT id FROM challenge_categories WHERE id = :id"), {"id": parent_id}).mappings().first()
        if parent is None:
            raise NotFound("category not found")
    category_id = uuid7()
    try:
        session.execute(
            text(
                """
                INSERT INTO challenge_categories (id, organization_id, name, parent_id)
                VALUES (:id, :organization_id, :name, :parent_id)
                """
            ),
            {
                "id": category_id,
                "organization_id": principal["organization_id"],
                "name": name,
                "parent_id": parent_id,
            },
        )
    except IntegrityError as exc:
        raise Conflict("category already exists") from exc
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.category_create",
        resource_type="challenge_category",
        resource_id=str(category_id),
        correlation_id=correlation_id,
    )
    row = session.execute(text("SELECT * FROM challenge_categories WHERE id = :id"), {"id": category_id}).mappings().one()
    return describe(dict(row))


def require_category(session: Session, category_id: UUID) -> None:
    row = session.execute(text("SELECT id FROM challenge_categories WHERE id = :id"), {"id": category_id}).mappings().first()
    if row is None:
        raise NotFound("category not found")
