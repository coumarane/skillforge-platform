"""HTTP routes for platform administration and break-glass."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from skillforge.administration import service
from skillforge.authorization import requires
from skillforge.db import get_session
from skillforge.schemas import BreakGlassRequest, CreateOrganizationRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.post("/api/v1/organizations", status_code=201)
def post_organization(
    body: CreateOrganizationRequest,
    request: Request,
    actor: dict = requires("platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return service.create_organization(session, actor, slug=body.slug, name=body.name, correlation_id=cid(request))


@router.get("/api/v1/organizations")
def get_organizations(actor: dict = requires("platform.organizations.manage"), session: Session = Depends(get_session)) -> dict:
    return service.list_organizations(session, actor)


@router.post("/api/v1/break-glass", status_code=201)
def post_break_glass(
    body: BreakGlassRequest,
    request: Request,
    actor: dict = requires("platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return service.open_break_glass(
        session,
        actor,
        organization_id=body.organization_id,
        reason=body.reason,
        duration_minutes=body.duration_minutes,
        correlation_id=cid(request),
    )


@router.get("/api/v1/break-glass")
def get_break_glass(
    active: bool = Query(default=False),
    actor: dict = requires("platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return service.list_break_glass(session, actor, active_only=active)


@router.post("/api/v1/break-glass/{grant_id}:revoke")
def post_break_glass_revoke(
    grant_id: UUID,
    request: Request,
    actor: dict = requires("platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return service.revoke_break_glass(session, actor, grant_id, cid(request))


@router.get("/api/v1/platform/audit-events")
def get_platform_audit(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=32),
    actor: dict = requires("platform.audit.read"),
    session: Session = Depends(get_session),
) -> dict:
    return service.list_platform_audit(session, actor, limit=limit, cursor=cursor)


@router.get("/api/v1/attempts/{attempt_id}/submissions")
def get_attempt_submissions(
    attempt_id: UUID,
    request: Request,
    actor: dict = requires("assessments.score", "platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return service.read_submissions(session, actor, attempt_id, cid(request))
