"""Organization-scoped teams and team membership."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skillforge.errors import Conflict, NotFound, ValidationFailed
from skillforge.ids import uuid7
from skillforge.services import audit, require


def describe_team(row: dict[str, Any], members: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    body = {
        "id": str(row["id"]),
        "name": row["name"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
    }
    if members is not None:
        body["members"] = members
    return body


def describe_member(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "membershipId": str(row["membership_id"]),
        "userId": str(row["user_id"]),
        "displayName": row["display_name"],
        "status": row["status"],
    }


def _team(session: Session, team_id: UUID) -> dict[str, Any]:
    row = session.execute(text("SELECT * FROM teams WHERE id = :id"), {"id": team_id}).mappings().first()
    if row is None:
        raise NotFound("team not found")
    return dict(row)


def _members(session: Session, team_id: UUID) -> list[dict[str, Any]]:
    rows = (
        session.execute(
            text(
                """
                SELECT tm.membership_id, m.user_id, m.status, u.display_name
                FROM team_members tm
                JOIN organization_memberships m ON m.id = tm.membership_id
                JOIN users u ON u.id = m.user_id
                WHERE tm.team_id = :team_id
                ORDER BY u.display_name, tm.membership_id
                """
            ),
            {"team_id": team_id},
        )
        .mappings()
        .all()
    )
    return [describe_member(dict(row)) for row in rows]


def list_teams(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "org.teams.manage")
    rows = session.execute(text("SELECT * FROM teams ORDER BY name, id")).mappings().all()
    return {"data": [describe_team(dict(row)) for row in rows], "page": {"nextCursor": None, "limit": 50}}


def create_team(session: Session, principal: dict[str, Any], *, name: str, correlation_id: str) -> dict[str, Any]:
    require(principal, "org.teams.manage")
    cleaned = name.strip()
    if not cleaned:
        raise ValidationFailed("name is required")
    team_id = uuid7()
    try:
        session.execute(
            text("INSERT INTO teams (id, organization_id, name) VALUES (:id, :organization_id, :name)"),
            {"id": team_id, "organization_id": principal["organization_id"], "name": cleaned},
        )
    except IntegrityError as exc:
        raise Conflict("team name already exists") from exc
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="team.created",
        resource_type="team",
        resource_id=str(team_id),
        correlation_id=correlation_id,
        metadata={"name": cleaned},
    )
    return describe_team(_team(session, team_id), [])


def get_team(session: Session, principal: dict[str, Any], team_id: UUID) -> dict[str, Any]:
    require(principal, "org.teams.manage")
    return describe_team(_team(session, team_id), _members(session, team_id))


def add_member(session: Session, principal: dict[str, Any], team_id: UUID, membership_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "org.teams.manage")
    _team(session, team_id)
    membership = (
        session.execute(
            text("SELECT id, status FROM organization_memberships WHERE id = :id"),
            {"id": membership_id},
        )
        .mappings()
        .first()
    )
    if membership is None:
        raise NotFound("membership not found")
    if membership["status"] != "active":
        raise ValidationFailed("only an active member of this organization can join a team")
    try:
        session.execute(
            text(
                """
                INSERT INTO team_members (team_id, membership_id, organization_id)
                VALUES (:team_id, :membership_id, :organization_id)
                """
            ),
            {"team_id": team_id, "membership_id": membership_id, "organization_id": principal["organization_id"]},
        )
    except IntegrityError as exc:
        raise Conflict("member is already on the team") from exc
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="team.member_added",
        resource_type="team",
        resource_id=str(team_id),
        correlation_id=correlation_id,
        metadata={"membershipId": str(membership_id)},
    )
    return describe_team(_team(session, team_id), _members(session, team_id))
