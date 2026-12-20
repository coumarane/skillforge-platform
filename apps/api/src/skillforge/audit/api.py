"""HTTP routes for the organization audit trail."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from skillforge.audit import service
from skillforge.authorization import requires
from skillforge.db import get_session
from skillforge.schemas import AuditVerifyRequest

router = APIRouter()


@router.get("/api/v1/audit-events")
def get_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=32),
    action: str | None = Query(default=None, max_length=64),
    resource_type: str | None = Query(default=None, alias="resourceType", max_length=64),
    actor_user_id: UUID | None = Query(default=None, alias="actorUserId"),
    occurred_from: datetime | None = Query(default=None, alias="from"),
    occurred_to: datetime | None = Query(default=None, alias="to"),
    organization_id: UUID | None = Query(default=None, alias="organizationId"),
    actor: dict = requires("org.audit.read", "platform.audit.read"),
    session: Session = Depends(get_session),
) -> dict:
    return service.list_events(
        session,
        actor,
        limit=limit,
        cursor=cursor,
        action=action,
        resource_type=resource_type,
        actor_user_id=actor_user_id,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        organization_id=organization_id,
    )


@router.post("/api/v1/audit-events:verify")
def post_audit_verify(
    body: AuditVerifyRequest | None = None,
    actor: dict = requires("org.audit.read"),
    session: Session = Depends(get_session),
) -> dict:
    from_seq = None if body is None else body.from_seq
    return service.verify_organization(session, actor, from_seq)
