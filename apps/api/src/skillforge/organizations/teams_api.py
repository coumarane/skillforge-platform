"""HTTP routes for organization teams."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from skillforge.authorization import requires
from skillforge.db import get_session
from skillforge.organizations import teams
from skillforge.schemas import AddTeamMemberRequest, CreateTeamRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/teams")
def get_teams(actor: dict = requires("org.teams.manage"), session: Session = Depends(get_session)) -> dict:
    return teams.list_teams(session, actor)


@router.post("/api/v1/teams", status_code=201)
def post_team(
    body: CreateTeamRequest,
    request: Request,
    actor: dict = requires("org.teams.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return teams.create_team(session, actor, name=body.name, correlation_id=cid(request))


@router.get("/api/v1/teams/{team_id}")
def get_team(team_id: UUID, actor: dict = requires("org.teams.manage"), session: Session = Depends(get_session)) -> dict:
    return teams.get_team(session, actor, team_id)


@router.post("/api/v1/teams/{team_id}/members")
def post_team_member(
    team_id: UUID,
    body: AddTeamMemberRequest,
    request: Request,
    actor: dict = requires("org.teams.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return teams.add_member(session, actor, team_id, body.membership_id, cid(request))
