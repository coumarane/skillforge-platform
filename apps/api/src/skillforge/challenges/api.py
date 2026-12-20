"""HTTP routes for challenge categories, assets, and version lifecycle."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from skillforge.authorization import requires
from skillforge.challenges import assets, categories
from skillforge.challenges import service as challenge_service
from skillforge.db import get_session
from skillforge.errors import ValidationFailed
from skillforge.schemas import CreateCategoryRequest, PatchChallengeVersionRequest, ReplacePrerequisitesRequest

router = APIRouter()


def cid(request: Request) -> str:
    return request.state.correlation_id


@router.get("/api/v1/challenges")
def get_challenges(actor: dict = requires("challenges.read"), session: Session = Depends(get_session)) -> dict:
    return challenge_service.list_challenges(session, actor)


@router.get("/api/v1/challenges/{challenge_id}")
def get_challenge(
    challenge_id: UUID,
    actor: dict = requires("challenges.read"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.get_challenge(session, actor, challenge_id)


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


@router.put("/api/v1/challenge-versions/{version_id}/prerequisites")
def put_prerequisites(
    version_id: UUID,
    body: ReplacePrerequisitesRequest,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.replace_prerequisites(
        session,
        actor,
        version_id,
        body.prerequisite_version_ids,
        cid(request),
    )


@router.patch("/api/v1/challenge-versions/{version_id}")
def patch_version(
    version_id: UUID,
    body: PatchChallengeVersionRequest,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.update_version(
        session,
        actor,
        version_id,
        version=body.version,
        title=body.title,
        instructions=body.instructions_markdown,
        difficulty=body.difficulty,
        estimated_duration_seconds=body.estimated_duration_seconds,
        options=[option.model_dump(by_alias=True) for option in body.options] if body.options is not None else None,
        correct_option_ids=body.correct_option_ids,
        scoring=body.scoring,
        penalize_extra=body.penalize_extra,
        rubric_max=body.rubric_max,
        skills=body.skills,
        tags=body.tags,
        criteria=[item.model_dump(mode="json", by_alias=False) for item in body.criteria] if body.criteria is not None else None,
        author_notes=body.author_notes,
        correlation_id=cid(request),
    )


@router.get("/api/v1/challenge-versions/{version_id}:preview")
def get_preview(
    version_id: UUID,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.preview_version(session, actor, version_id)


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


@router.post("/api/v1/challenges/{challenge_id}:duplicate")
def post_duplicate(
    challenge_id: UUID,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.duplicate_challenge(session, actor, challenge_id, cid(request))


@router.post("/api/v1/challenges/{challenge_id}/versions")
def post_challenge_version(
    challenge_id: UUID,
    request: Request,
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    return challenge_service.draft_new_version(session, actor, challenge_id, cid(request))


@router.post("/api/v1/challenge-versions/{version_id}/assets")
async def post_asset(
    version_id: UUID,
    request: Request,
    kind: Literal["starter", "resource", "setup", "test", "policy", "solution"] = Form(),
    file: UploadFile = File(),
    actor: dict = requires("challenges.write"),
    session: Session = Depends(get_session),
) -> dict:
    body = await file.read()
    media_type = (file.content_type or "").split(";")[0].strip().lower()
    if not media_type:
        raise ValidationFailed("media type is required")
    return assets.upload_asset(
        session,
        actor,
        version_id=version_id,
        kind=kind,
        media_type=media_type,
        body=body,
        correlation_id=cid(request),
    )


@router.get("/api/v1/assets/{asset_id}")
def get_asset(
    asset_id: UUID,
    actor: dict = requires("challenges.read", "attempts.take"),
    session: Session = Depends(get_session),
) -> Response:
    metadata, body = assets.download_asset(session, actor, asset_id)
    return Response(content=body, media_type=metadata["mediaType"])
