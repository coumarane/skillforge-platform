"""HTTP routes for challenge categories."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from skillforge.authorization import requires
from skillforge.challenges import categories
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
