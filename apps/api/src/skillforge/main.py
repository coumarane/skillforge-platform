import json
import time
from datetime import timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge import erasure_ledger
from skillforge.administration.api import router as administration_router
from skillforge.assessments.api import router as assessments_router
from skillforge.audit.api import router as audit_router
from skillforge.authorization import SESSION_COOKIE, public, requires, signed_in
from skillforge.candidates.api import router as candidates_router
from skillforge.challenges.api import router as challenges_router
from skillforge.config import get_settings
from skillforge.db import get_engine, get_session
from skillforge.errors import SkillForgeError
from skillforge.idempotency import replay_or_store, request_hash
from skillforge.identity import (
    LoginFailed,
    ReauthenticationNeeded,
    begin_invitation_login,
    begin_login,
    complete_login,
    describe_user,
    logout_url,
)
from skillforge.ids import hash_secret, uuid7
from skillforge.logs import configure as configure_logs
from skillforge.logs import logger
from skillforge.organizations import (
    describe_membership,
    get_organization,
    select_organization,
    set_legal_hold,
    staff_memberships,
    suspend_organization,
    update_organization,
)
from skillforge.organizations.api import router as organizations_router
from skillforge.organizations.teams_api import router as teams_router
from skillforge.rate_limit import client_ip, hit
from skillforge.schemas import (
    BatchInvitationRequest,
    CandidateHoldResponse,
    ChooseOrganizationRequest,
    CreateChallengeRequest,
    CreateInvitationRequest,
    DevLoginRequest,
    FollowUpNoteRequest,
    ManualReviewRequest,
    ObservationRequest,
    OrganizationResponse,
    PatchAssignmentRequest,
    PatchOrganizationRequest,
    PublishReportRequest,
    RedeemInvitationRequest,
    SaveDraftRequest,
    StaffInvitationLoginRequest,
    StartAttemptRequest,
    WorkspaceRequest,
)
from skillforge.services import (
    add_follow_up_note,
    add_manual_review,
    candidate_view,
    create_challenge,
    dev_login,
    export_candidate,
    invite_candidate,
    invite_candidates_batch,
    list_follow_up_notes,
    list_item_evaluations,
    open_observation,
    publish_report,
    publish_version,
    read_report,
    redeem_invitation,
    report_csv,
    request_workspace,
    save_draft,
    set_observation,
    start_attempt,
    submit_attempt,
    update_assignment_accommodation,
)
from skillforge.validation import validation_errors

CSRF_COOKIE = "sf_csrf"
CSRF_EXEMPT = {
    "/api/v1/auth/dev-login",
    "/api/v1/auth/login",
    "/api/v1/auth/callback",
    "/api/v1/invitations:redeem",
    "/api/v1/auth/login:invitation",
    "/health",
    "/ready",
}

CORS_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CORS_HEADERS = ["content-type", "x-csrf-token", "idempotency-key", "x-correlation-id"]


def cors_origins(raw: str) -> list[str]:
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if "*" in origins:
        raise RuntimeError("CORS refuses '*' when credentials are allowed")
    return origins


def create_app() -> FastAPI:
    settings = get_settings()
    local = settings.env == "local"
    configure_logs("api")
    application = FastAPI(
        title="SkillForge",
        version="0.1.0",
        docs_url="/docs" if local else None,
        redoc_url="/redoc" if local else None,
        openapi_url="/openapi.json" if local else None,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(settings.cors_origins),
        allow_credentials=True,
        allow_methods=CORS_METHODS,
        allow_headers=CORS_HEADERS,
    )
    return application


app = create_app()
app.include_router(organizations_router)
app.include_router(teams_router)
app.include_router(candidates_router)
app.include_router(challenges_router)
app.include_router(audit_router)
app.include_router(assessments_router)
app.include_router(administration_router)


@app.middleware("http")
async def correlation_and_csrf(request: Request, call_next):
    started = time.perf_counter()
    correlation_id = request.headers.get("x-correlation-id") or str(uuid7())
    request.state.correlation_id = correlation_id
    if request.url.path != "/health" and not await run_in_threadpool(erasure_ledger.gate_open):
        # Fail closed after a restore that brought back erased candidates (issue #248). Liveness still answers.
        closed = JSONResponse(
            status_code=503,
            content=_problem(
                503,
                "urn:skillforge:problem:erasure-reconciliation-pending",
                "Service unavailable",
                "Erasure reconciliation is pending",
                request,
            ),
            headers={"Retry-After": "30"},
        )
        _access_line(request, closed.status_code, started)
        return closed
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path not in CSRF_EXEMPT:
        token = request.cookies.get(SESSION_COOKIE)
        header = request.headers.get("x-csrf-token")
        if not token or not header or not _csrf_matches(token, header):
            refused = JSONResponse(
                status_code=403,
                content=_problem(403, "urn:skillforge:problem:forbidden", "Forbidden", "CSRF token is missing", request),
            )
            _access_line(request, refused.status_code, started)
            return refused
    try:
        response = await call_next(request)
    except Exception:
        _access_line(request, 500, started)
        raise
    response.headers["X-Correlation-Id"] = correlation_id
    _access_line(request, response.status_code, started)
    return response


def _access_line(request: Request, status: int, started: float) -> None:
    # The route template, never the raw path or query string: those can carry
    # an OIDC code, state, or an identifier the caller should not see logged.
    route = getattr(request.scope.get("route"), "path", None) or "unmatched"
    principal = getattr(request.state, "principal", None) or {}
    logger().info(
        "request",
        extra={
            "correlation_id": request.state.correlation_id,
            "organization_id": principal.get("organization_id"),
            "user_id": principal.get("user_id"),
            "method": request.method,
            "route": route,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )


def _csrf_matches(token: str, header: str) -> bool:
    with get_engine().connect() as connection:
        row = connection.execute(
            text("SELECT csrf_token FROM sessions WHERE token_hash = :token_hash AND revoked_at IS NULL"),
            {"token_hash": hash_secret(token)},
        ).first()
    return row is not None and row[0] == header


def _problem(status: int, problem_type: str, title: str, detail: str, request: Request) -> dict:
    return {
        "type": problem_type,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "correlationId": getattr(request.state, "correlation_id", ""),
    }


@app.exception_handler(SkillForgeError)
async def handle_domain(request: Request, exc: SkillForgeError) -> JSONResponse:
    body = _problem(exc.status, exc.type, exc.title, exc.detail, request)
    body["errors"] = exc.errors
    headers = {}
    retry_after = getattr(exc, "retry_after", None)
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(status_code=exc.status, content=body, headers=headers)


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    body = _problem(422, "urn:skillforge:problem:validation", "Validation failed", "The request is invalid.", request)
    body["errors"] = validation_errors(exc)
    return JSONResponse(status_code=422, content=body)


def _cookies(response, issued: dict[str, str]):
    secure = get_settings().env != "local"
    response.set_cookie(SESSION_COOKIE, issued["token"], httponly=True, samesite="lax", secure=secure, path="/")
    response.set_cookie(CSRF_COOKIE, issued["csrf"], httponly=False, samesite="lax", secure=secure, path="/")
    return response


def cid(request: Request) -> str:
    return request.state.correlation_id


@app.get("/health", dependencies=[public("liveness probe, fixed answer")])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", dependencies=[public("readiness probe, no data")])
def ready() -> dict[str, str]:
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/api/v1/auth/login", dependencies=[public("starts sign-in")])
def oidc_login(request: Request, returnTo: str | None = None, reauthenticate: bool = False, session: Session = Depends(get_session)) -> RedirectResponse:
    hit("login", client_ip(request.client.host if request.client else None), get_settings().rate_limit_login_per_minute)
    return RedirectResponse(begin_login(session, returnTo, reauthenticate=reauthenticate), status_code=302)


@app.get("/api/v1/auth/callback", dependencies=[public("protected by the single-use OIDC state")])
def oidc_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    session: Session = Depends(get_session),
) -> RedirectResponse:
    hit("callback", client_ip(request.client.host if request.client else None), get_settings().rate_limit_login_per_minute)
    try:
        if error or not code or not state:
            raise LoginFailed("cancelled" if error == "access_denied" else "provider_error")
        try:
            issued, return_to = complete_login(session, state=state, code=code, correlation_id=cid(request))
        except httpx.HTTPError as exc:
            raise LoginFailed("provider_unavailable") from exc
    except ReauthenticationNeeded:
        # A platform-only administrator came back with an old provider sign-in: ask the provider for a fresh one.
        return RedirectResponse("/api/v1/auth/login?" + urlencode({"reauthenticate": "true"}), status_code=302)
    except LoginFailed as exc:
        # The detail is a fixed code; never echo provider input back to the browser.
        return RedirectResponse("/sign-in?" + urlencode({"login_error": exc.detail}), status_code=302)
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        # The browser's earlier session ends when a new sign-in replaces it, so a re-authentication leaves one session.
        session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE token_hash = :token_hash AND revoked_at IS NULL"),
            {"token_hash": hash_secret(previous)},
        )
    return _cookies(RedirectResponse(return_to, status_code=302), issued)


@app.post("/api/v1/auth/dev-login", dependencies=[public("local only, off unless SKILLFORGE_DEV_LOGIN")])
def login(body: DevLoginRequest, request: Request, session: Session = Depends(get_session)) -> JSONResponse:
    issued = dev_login(session, body.email, cid(request))
    response = JSONResponse({"status": "ok"})
    return _cookies(response, issued)


@app.post("/api/v1/auth/logout")
def logout(request: Request, actor: dict = signed_in(), session: Session = Depends(get_session)) -> JSONResponse:
    token = request.cookies.get(SESSION_COOKIE, "")
    session.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE token_hash = :token_hash"),
        {"token_hash": hash_secret(token)},
    )
    response = JSONResponse({"status": "revoked", "userId": str(actor["user_id"]), "logoutUrl": logout_url()})
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@app.get("/api/v1/me")
def me(actor: dict = signed_in(), session: Session = Depends(get_session)) -> dict:
    user = describe_user(session, actor["user_id"])
    memberships = [] if actor["candidate_id"] else [describe_membership(row) for row in staff_memberships(session, actor["user_id"])]
    active = str(actor["organization_id"]) if actor["organization_id"] else None
    return {
        "userId": str(actor["user_id"]),
        "email": user["email"],
        "displayName": user["display_name"],
        "organizationId": active,
        "activeOrganization": next((m for m in memberships if m["organizationId"] == active), None),
        "memberships": memberships,
        "candidateId": str(actor["candidate_id"]) if actor["candidate_id"] else None,
        "permissions": sorted(actor["permissions"]),
        "platformAccess": _platform_access(actor),
    }


def _platform_access(actor: dict) -> dict | None:
    """When platform permissions end, and until when sensitive platform operations are allowed (issue #246)."""
    if not actor.get("platform_admin"):
        return None
    settings = get_settings()
    auth_time = actor.get("auth_time")
    recent_until = auth_time + timedelta(minutes=settings.platform_recent_mfa_minutes) if auth_time else None
    return {
        "expiresAt": actor["platform_expires_at"].isoformat(),
        "idleTimeoutMinutes": settings.platform_session_idle_minutes,
        "recentAuthenticationUntil": recent_until.isoformat() if recent_until else None,
    }


@app.post("/api/v1/me/organization")
def choose_organization(body: ChooseOrganizationRequest, request: Request, actor: dict = signed_in(), session: Session = Depends(get_session)) -> dict:
    return {"activeOrganization": select_organization(session, actor, body.organization_id, cid(request))}


@app.get("/api/v1/organizations/{organization_id}", response_model=OrganizationResponse)
def get_organization_route(organization_id: UUID, actor: dict = signed_in(), session: Session = Depends(get_session)) -> dict:
    return get_organization(session, actor, organization_id)


@app.post("/api/v1/organizations/{organization_id}:suspend", response_model=OrganizationResponse)
def suspend_organization_route(
    organization_id: UUID,
    request: Request,
    actor: dict = requires("platform.organizations.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return suspend_organization(session, actor, organization_id, cid(request))


@app.patch("/api/v1/organizations/{organization_id}", response_model=OrganizationResponse)
def patch_organization_route(
    organization_id: UUID,
    body: PatchOrganizationRequest,
    request: Request,
    actor: dict = requires("org.settings.manage"),
    session: Session = Depends(get_session),
) -> dict:
    return update_organization(session, actor, organization_id, body, cid(request))


@app.post("/api/v1/candidates/{candidate_id}:hold", response_model=CandidateHoldResponse)
def hold_candidate(candidate_id: UUID, request: Request, actor: dict = requires("candidates.delete"), session: Session = Depends(get_session)) -> dict:
    return set_legal_hold(session, actor, candidate_id, True, cid(request))


@app.post("/api/v1/candidates/{candidate_id}:release-hold", response_model=CandidateHoldResponse)
def release_candidate_hold(candidate_id: UUID, request: Request, actor: dict = requires("candidates.delete"), session: Session = Depends(get_session)) -> dict:
    return set_legal_hold(session, actor, candidate_id, False, cid(request))


@app.post("/api/v1/auth/login:invitation", dependencies=[public("protected by the single-use staff invitation token")])
def oidc_invitation_login(body: StaffInvitationLoginRequest, request: Request, session: Session = Depends(get_session)) -> dict:
    hit("login", client_ip(request.client.host if request.client else None), get_settings().rate_limit_login_per_minute)
    return {"authorizationUrl": begin_invitation_login(session, body.token)}


@app.post("/api/v1/invitations:redeem", dependencies=[public("protected by the single-use invitation token")])
def redeem(body: RedeemInvitationRequest, request: Request, session: Session = Depends(get_session)) -> JSONResponse:
    limit = get_settings().rate_limit_redeem_per_minute
    hit("redeem-ip", client_ip(request.client.host if request.client else None), limit)
    hit("redeem-token", body.token, limit)
    issued = redeem_invitation(session, body.token, cid(request))
    response = JSONResponse({"assignmentId": issued["assignmentId"]})
    return _cookies(response, issued)


@app.post("/api/v1/challenges")
def post_challenge(body: CreateChallengeRequest, request: Request, actor: dict = requires("challenges.write"), session: Session = Depends(get_session)) -> dict:
    return create_challenge(
        session,
        actor,
        slug=body.slug,
        type_key=body.type,
        title=body.title,
        instructions=body.instructions_markdown,
        difficulty=body.difficulty,
        estimated_duration_seconds=body.estimated_duration_seconds,
        options=[option.model_dump(by_alias=True) for option in body.options],
        correct_option_ids=body.correct_option_ids,
        scoring=body.scoring,
        penalize_extra=body.penalize_extra,
        rubric_max=body.rubric_max,
        skills=body.skills,
        tags=body.tags,
        category_id=body.category_id,
        criteria=[item.model_dump(mode="json", by_alias=False) for item in body.criteria],
        author_notes=body.author_notes,
        correlation_id=cid(request),
    )


@app.get("/api/v1/challenge-versions/{version_id}")
def get_challenge_version(version_id: UUID, actor: dict = requires("challenges.read"), session: Session = Depends(get_session)) -> dict:
    from skillforge.challenges.service import get_version

    return get_version(session, actor, version_id)


@app.post("/api/v1/challenge-versions/{version_id}:publish")
def post_publish(version_id: UUID, request: Request, actor: dict = requires("challenges.publish"), session: Session = Depends(get_session)) -> dict:
    return publish_version(session, actor, version_id, cid(request))


def _idempotent(request: Request, session: Session, actor: dict, body: dict, compute):
    key = request.headers.get("idempotency-key")
    digest = request_hash(request.method, request.url.path, body)
    status, payload = replay_or_store(session, actor, key, digest, compute)
    return JSONResponse(payload, status_code=status)


@app.post("/api/v1/invitations")
def post_invitation(
    body: CreateInvitationRequest, request: Request, actor: dict = requires("assessments.invite"), session: Session = Depends(get_session)
) -> JSONResponse:
    payload = body.model_dump(mode="json", by_alias=True)
    return _idempotent(
        request,
        session,
        actor,
        payload,
        lambda: invite_candidate(
            session,
            actor,
            event_id=body.event_id,
            email=body.email,
            display_name=body.display_name or body.email,
            accommodation_seconds=body.accommodation_seconds,
            correlation_id=cid(request),
        ),
    )


@app.post("/api/v1/invitations:batch")
def post_invitation_batch(
    body: BatchInvitationRequest, request: Request, actor: dict = requires("assessments.invite"), session: Session = Depends(get_session)
) -> JSONResponse:
    payload = body.model_dump(mode="json", by_alias=True)
    return _idempotent(
        request,
        session,
        actor,
        payload,
        lambda: invite_candidates_batch(
            session,
            actor,
            event_id=body.event_id,
            rows=[row.model_dump() for row in body.rows],
            correlation_id=cid(request),
        ),
    )


@app.patch("/api/v1/assignments/{assignment_id}")
def patch_assignment(
    assignment_id: UUID,
    body: PatchAssignmentRequest,
    request: Request,
    actor: dict = requires("assessments.invite"),
    session: Session = Depends(get_session),
) -> dict:
    return update_assignment_accommodation(
        session,
        actor,
        assignment_id,
        body.accommodation_seconds,
        correlation_id=cid(request),
    )


@app.post("/api/v1/attempts")
def post_attempt(body: StartAttemptRequest, request: Request, actor: dict = requires("attempts.take"), session: Session = Depends(get_session)) -> JSONResponse:
    payload = body.model_dump(mode="json", by_alias=True)
    return _idempotent(
        request,
        session,
        actor,
        payload,
        lambda: start_attempt(session, actor, body.assignment_id, correlation_id=cid(request)),
    )


@app.get("/api/v1/attempts/{attempt_id}")
def get_attempt(
    attempt_id: UUID,
    actor: dict = requires("attempts.take", "assessments.monitor", "assessments.score"),
    session: Session = Depends(get_session),
) -> dict:
    return candidate_view(session, actor, attempt_id)


@app.put("/api/v1/attempts/{attempt_id}/items/{item_id}/draft")
def put_draft(
    attempt_id: UUID,
    item_id: UUID,
    body: SaveDraftRequest,
    actor: dict = requires("attempts.take"),
    session: Session = Depends(get_session),
) -> dict:
    return save_draft(session, actor, attempt_id, item_id, body.draft, body.draft_version)


@app.post("/api/v1/attempts/{attempt_id}:submit")
def post_submit(attempt_id: UUID, request: Request, actor: dict = requires("attempts.take"), session: Session = Depends(get_session)) -> JSONResponse:
    def compute():
        result = submit_attempt(session, actor, attempt_id, correlation_id=cid(request))
        return json.loads(json.dumps(result, default=str))

    return _idempotent(request, session, actor, {"attemptId": str(attempt_id)}, compute)


@app.get("/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
def get_item_evaluations(
    attempt_id: UUID,
    item_id: UUID,
    actor: dict = requires("assessments.score", "assessments.monitor"),
    session: Session = Depends(get_session),
) -> dict:
    return list_item_evaluations(session, actor, attempt_id, item_id)


@app.get("/api/v1/attempts/{attempt_id}/notes")
def get_follow_up_notes(
    attempt_id: UUID,
    actor: dict = requires("assessments.score", "assessments.monitor"),
    session: Session = Depends(get_session),
) -> dict:
    return list_follow_up_notes(session, actor, attempt_id)


@app.post("/api/v1/attempts/{attempt_id}/notes")
def post_follow_up_note(
    attempt_id: UUID,
    body: FollowUpNoteRequest,
    request: Request,
    actor: dict = requires("assessments.score"),
    session: Session = Depends(get_session),
) -> dict:
    return add_follow_up_note(session, actor, attempt_id=attempt_id, body=body.body, correlation_id=cid(request))


@app.post("/api/v1/manual-reviews")
def post_review(body: ManualReviewRequest, request: Request, actor: dict = requires("assessments.score"), session: Session = Depends(get_session)) -> dict:
    return add_manual_review(
        session,
        actor,
        attempt_id=body.attempt_id,
        item_id=body.item_id,
        criterion_id=body.criterion_id,
        score=body.score,
        comments=body.comments,
        correlation_id=cid(request),
    )


@app.post("/api/v1/attempts/{attempt_id}/report:publish")
def post_report(
    attempt_id: UUID,
    request: Request,
    actor: dict = requires("reports.publish"),
    session: Session = Depends(get_session),
    body: PublishReportRequest | None = None,
) -> JSONResponse:
    included = [] if body is None else [str(review_id) for review_id in body.included_review_ids]
    return _idempotent(
        request,
        session,
        actor,
        {"attemptId": str(attempt_id), "includedReviewIds": included},
        lambda: publish_report(session, actor, attempt_id, cid(request), included_review_ids=included),
    )


@app.get("/api/v1/attempts/{attempt_id}/report")
def get_report(attempt_id: UUID, actor: dict = requires("reports.read"), session: Session = Depends(get_session)) -> dict:
    return read_report(session, actor, attempt_id)


@app.get("/api/v1/attempts/{attempt_id}/report.csv")
def get_report_csv(attempt_id: UUID, actor: dict = requires("reports.read"), session: Session = Depends(get_session)) -> PlainTextResponse:
    return PlainTextResponse(report_csv(session, actor, attempt_id), media_type="text/csv")


@app.post("/api/v1/candidates/{candidate_id}:export")
def post_export(
    candidate_id: UUID,
    request: Request,
    actor: dict = requires("candidates.export"),
    session: Session = Depends(get_session),
) -> dict:
    return export_candidate(session, actor, candidate_id, cid(request))


@app.post("/api/v1/candidates/{candidate_id}:delete")
def post_delete(candidate_id: UUID, request: Request, actor: dict = requires("candidates.delete"), session: Session = Depends(get_session)) -> JSONResponse:
    from skillforge.candidates.deletion import request_deletion

    body, status = request_deletion(session, actor, candidate_id, cid(request))
    return JSONResponse(body, status_code=status)


@app.post("/api/v1/attempts/{attempt_id}:observation")
def post_observation(attempt_id: UUID, body: ObservationRequest, actor: dict = requires("workspaces.observe"), session: Session = Depends(get_session)) -> dict:
    return set_observation(session, actor, attempt_id, body.enabled)


@app.post("/api/v1/attempts/{attempt_id}:observe")
def post_observe(attempt_id: UUID, actor: dict = requires("workspaces.observe"), session: Session = Depends(get_session)) -> dict:
    return open_observation(session, actor, attempt_id)


@app.post("/api/v1/attempts/{attempt_id}/workspace")
def post_workspace(
    attempt_id: UUID,
    body: WorkspaceRequest,
    request: Request,
    actor: dict = requires("attempts.take"),
    session: Session = Depends(get_session),
) -> JSONResponse:
    payload = body.model_dump(mode="json", by_alias=True)
    return _idempotent(
        request,
        session,
        actor,
        payload,
        lambda: request_workspace(session, actor, attempt_id, body.spec),
    )
