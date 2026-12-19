"""HTTP routes for assessment templates."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from skillforge.assessments import service
from skillforge.authorization import requires
from skillforge.db import get_session
from skillforge.schemas import AddAssessmentItemRequest, CreateAssessmentRequest, PatchAssessmentRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/assessments")
def get_assessments(actor: dict = requires("assessments.read"), session: Session = Depends(get_session)) -> dict:
    return service.list_assessments(session, actor)


@router.post("/api/v1/assessments")
def post_assessment(
    body: CreateAssessmentRequest,
    request: Request,
    actor: dict = requires("assessments.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.create_assessment(
        session,
        actor,
        title=body.title,
        duration_seconds=body.duration_seconds,
        passing_threshold_percent=body.passing_threshold_percent,
        randomize_order=body.randomize_order,
        tools_policy=body.tools_policy,
        documentation_policy=body.documentation_policy,
        correlation_id=cid(request),
    )


@router.get("/api/v1/assessments/{assessment_id}")
def get_assessment_route(
    assessment_id: UUID,
    actor: dict = requires("assessments.read"),
    session: Session = Depends(get_session),
) -> dict:
    return service.get_assessment(session, actor, assessment_id)


@router.patch("/api/v1/assessments/{assessment_id}")
def patch_assessment_route(
    assessment_id: UUID,
    body: PatchAssessmentRequest,
    request: Request,
    actor: dict = requires("assessments.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.patch_assessment(
        session,
        actor,
        assessment_id,
        version=body.version,
        title=body.title,
        duration_seconds=body.duration_seconds,
        passing_threshold_percent=body.passing_threshold_percent,
        threshold_set="passing_threshold_percent" in body.model_fields_set,
        randomize_order=body.randomize_order,
        tools_policy=body.tools_policy,
        documentation_policy=body.documentation_policy,
        correlation_id=cid(request),
    )


@router.post("/api/v1/assessments/{assessment_id}/items")
def post_assessment_item(
    assessment_id: UUID,
    body: AddAssessmentItemRequest,
    request: Request,
    actor: dict = requires("assessments.write"),
    session: Session = Depends(get_session),
) -> dict:
    return service.add_item(
        session,
        actor,
        assessment_id,
        challenge_version_id=body.challenge_version_id,
        weight=body.weight,
        mandatory=body.mandatory,
        correlation_id=cid(request),
    )
