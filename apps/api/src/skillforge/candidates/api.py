"""HTTP routes for candidate profiles and job positions."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from skillforge.authorization import requires
from skillforge.candidates import service
from skillforge.db import get_session
from skillforge.schemas import CreateCandidateRequest, CreatePositionRequest, PatchCandidateRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/candidates")
def get_candidates(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default=None, max_length=32),
    email: str | None = Query(default=None, max_length=320),
    actor: dict = requires("candidates.read"),
    session: Session = Depends(get_session),
) -> dict:
    return service.list_candidates(session, actor, limit=limit, cursor=cursor, status=status, email=email)


@router.post("/api/v1/candidates")
def post_candidate(
    body: CreateCandidateRequest,
    request: Request,
    actor: dict = requires("candidates.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.create_candidate(
        session,
        actor,
        email=body.email,
        display_name=body.display_name,
        job_position_id=body.job_position_id,
        correlation_id=cid(request),
    )


@router.get("/api/v1/candidates/{candidate_id}")
def get_candidate(candidate_id: UUID, actor: dict = requires("candidates.read"), session: Session = Depends(get_session)) -> dict:
    return service.get_candidate(session, actor, candidate_id)


@router.patch("/api/v1/candidates/{candidate_id}")
def patch_candidate(
    candidate_id: UUID,
    body: PatchCandidateRequest,
    request: Request,
    actor: dict = requires("candidates.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.update_candidate(
        session,
        actor,
        candidate_id,
        display_name=body.display_name,
        job_position_id=body.job_position_id,
        clear_position=body.job_position_id is None and "job_position_id" in body.model_fields_set,
        correlation_id=cid(request),
    )


@router.post("/api/v1/candidates/{candidate_id}:withdraw")
def post_withdraw(
    candidate_id: UUID,
    request: Request,
    actor: dict = requires("candidates.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.transition_candidate(session, actor, candidate_id, target="withdrawn", correlation_id=cid(request))


@router.post("/api/v1/candidates/{candidate_id}:archive")
def post_archive(
    candidate_id: UUID,
    request: Request,
    actor: dict = requires("candidates.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.transition_candidate(session, actor, candidate_id, target="archived", correlation_id=cid(request))


@router.get("/api/v1/positions")
def get_positions(actor: dict = requires("candidates.read"), session: Session = Depends(get_session)) -> dict:
    return service.list_positions(session, actor)


@router.post("/api/v1/positions")
def post_position(
    body: CreatePositionRequest,
    request: Request,
    actor: dict = requires("candidates.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.create_position(
        session,
        actor,
        title=body.title,
        description=body.description,
        status=body.status,
        correlation_id=cid(request),
    )
