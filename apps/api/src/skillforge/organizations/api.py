"""HTTP routes for staff members and invitations."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from skillforge.authorization import requires, signed_in
from skillforge.db import get_session
from skillforge.organizations import members
from skillforge.schemas import CreateMemberInvitationRequest, MemberRolesRequest, SuspendMemberRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/members")
def get_members(
    status: str | None = Query(default=None, max_length=32),
    actor: dict = signed_in(),
    session: Session = Depends(get_session),
) -> dict:
    return members.list_members(session, actor, status)


@router.get("/api/v1/members/{membership_id}")
def get_member(membership_id: UUID, actor: dict = requires("org.members.manage"), session: Session = Depends(get_session)) -> dict:
    return members.get_member(session, actor, membership_id)


@router.put("/api/v1/members/{membership_id}/roles")
def put_member_roles(
    membership_id: UUID,
    body: MemberRolesRequest,
    request: Request,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return members.replace_roles(session, actor, membership_id, body.roles, cid(request))


@router.post("/api/v1/members/{membership_id}:suspend")
def post_suspend_member(
    membership_id: UUID,
    request: Request,
    body: SuspendMemberRequest | None = None,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> dict:
    reason = None if body is None else body.reason
    return members.suspend_member(session, actor, membership_id, cid(request), reason)


@router.post("/api/v1/members/{membership_id}:reactivate")
def post_reactivate_member(
    membership_id: UUID,
    request: Request,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return members.reactivate_member(session, actor, membership_id, cid(request))


@router.delete("/api/v1/members/{membership_id}", status_code=204)
def delete_member(
    membership_id: UUID,
    request: Request,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> Response:
    members.remove_member(session, actor, membership_id, cid(request))
    return Response(status_code=204)


@router.get("/api/v1/member-invitations")
def get_member_invitations(
    status: str | None = Query(default=None, max_length=32),
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return members.list_invitations(session, actor, status)


@router.post("/api/v1/member-invitations", status_code=201)
def post_member_invitation(
    body: CreateMemberInvitationRequest,
    request: Request,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return members.create_invitation(
        session,
        actor,
        email=body.email,
        display_name=body.display_name,
        roles=body.roles,
        correlation_id=cid(request),
    )


@router.post("/api/v1/member-invitations/{invitation_id}:revoke", status_code=204)
def post_revoke_member_invitation(
    invitation_id: UUID,
    request: Request,
    actor: dict = requires("org.members.manage"),
    session: Session = Depends(get_session),
) -> Response:
    members.revoke_invitation(session, actor, invitation_id, cid(request))
    return Response(status_code=204)
