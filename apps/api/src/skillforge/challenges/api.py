"""HTTP routes for challenge categories and version lifecycle."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from skillforge.authorization import requires
from skillforge.challenges import categories
from skillforge.challenges import service as challenge_service
from skillforge.db import get_session
from skillforge.schemas import CreateCategoryRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/challenge-categories")
def get_categories(actor: dict = requires("challenges.read"), session: Session = Depends(get_session)) -> dict:
    return categories.list_categories(session, actor)


@router.post("/api/v1/challenge-categories")
def post_category(
    body: CreateCategoryRequest,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return categories.create_category(
        session,
        actor,
        name=body.name,
        parent_id=body.parent_id,
        correlation_id=cid(request),
    )


@router.post("/api/v1/challenge-versions/{version_id}:submit-review")
def post_submit_review(
    version_id: UUID,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.submit_review(session, actor, version_id, cid(request))


@router.post("/api/v1/challenge-versions/{version_id}:archive")
def post_archive(
    version_id: UUID,
    request: Request,
    actor: dict = requires("challenges.publish"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.archive_version(session, actor, version_id, cid(request))


@router.post("/api/v1/challenges/{challenge_id}/versions")
def post_challenge_version(
    challenge_id: UUID,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.draft_new_version(session, actor, challenge_id, cid(request))
