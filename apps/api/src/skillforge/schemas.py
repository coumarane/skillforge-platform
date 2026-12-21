"""Pydantic request models for the existing API routes."""

from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

_ACCENT = re.compile(r"^#[0-9A-Fa-f]{6}$")
_REGION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_HTML = re.compile(r"[<>]")
_PRIVACY_URL = re.compile(r"^https?://[^\s<>]+$")
BRANDING_MAX_BYTES = 2048
PRIVACY_NOTICE_URL_MAX = 2000
LAWFUL_BASIS_NOTE_MAX = 4000


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, alias_generator=to_camel, populate_by_name=True)


class DevLoginRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)


class ChooseOrganizationRequest(ApiModel):
    organization_id: str = Field(default="", max_length=64)


class RedeemInvitationRequest(ApiModel):
    token: str = Field(min_length=1, max_length=512)


class ChallengeOption(ApiModel):
    id: str = Field(min_length=1, max_length=64)
    markdown: str = Field(min_length=1, max_length=4000)


class RubricCriterion(ApiModel):
    key: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    weight: Decimal = Field(gt=0, le=Decimal("1000"))
    max_score: Decimal = Field(gt=0, le=Decimal("1000"))
    notes: str = Field(default="", max_length=4000)


class CreateCategoryRequest(ApiModel):
    name: str = Field(min_length=1, max_length=80)
    parent_id: UUID | None = None


class ReplacePrerequisitesRequest(ApiModel):
    prerequisite_version_ids: list[UUID] = Field(default_factory=list, max_length=50)


class CreateChallengeRequest(ApiModel):
    slug: str = Field(min_length=1, max_length=80)
    type: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    instructions_markdown: str = Field(default="", max_length=20000)
    difficulty: Literal["beginner", "intermediate", "advanced", "expert"] = "intermediate"
    estimated_duration_seconds: int = Field(default=600, ge=60, le=86400)
    options: list[ChallengeOption] = Field(default_factory=list, max_length=50)
    correct_option_ids: list[str] = Field(default_factory=list, max_length=50)
    scoring: str = Field(default="all_or_nothing", max_length=64)
    penalize_extra: bool = False
    rubric_max: Decimal = Field(default=Decimal("1"), gt=0, le=Decimal("1000"))
    skills: list[str] = Field(default_factory=list, max_length=20)
    tags: list[str] = Field(default_factory=list, max_length=20)
    category_id: UUID | None = None
    criteria: list[RubricCriterion] = Field(default_factory=list, max_length=20)
    author_notes: str = Field(default="", max_length=8000)


class PatchChallengeVersionRequest(ApiModel):
    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    instructions_markdown: str | None = Field(default=None, max_length=20000)
    difficulty: Literal["beginner", "intermediate", "advanced", "expert"] | None = None
    estimated_duration_seconds: int | None = Field(default=None, ge=60, le=86400)
    options: list[ChallengeOption] | None = Field(default=None, max_length=50)
    correct_option_ids: list[str] | None = Field(default=None, max_length=50)
    scoring: str | None = Field(default=None, max_length=64)
    penalize_extra: bool | None = None
    rubric_max: Decimal | None = Field(default=None, gt=0, le=Decimal("1000"))
    skills: list[str] | None = Field(default=None, max_length=20)
    tags: list[str] | None = Field(default=None, max_length=20)
    criteria: list[RubricCriterion] | None = Field(default=None, max_length=20)
    author_notes: str | None = Field(default=None, max_length=8000)


class CreateAssessmentRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    duration_seconds: int = Field(default=3600, ge=60, le=86400)
    passing_threshold_percent: Decimal | None = Field(default=None, ge=0, le=100)
    randomize_order: bool = False
    tools_policy: str = Field(default="", max_length=4000)
    documentation_policy: str = Field(default="", max_length=4000)


class PatchAssessmentRequest(ApiModel):
    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    duration_seconds: int | None = Field(default=None, ge=60, le=86400)
    passing_threshold_percent: Decimal | None = Field(default=None, ge=0, le=100)
    randomize_order: bool | None = None
    tools_policy: str | None = Field(default=None, max_length=4000)
    documentation_policy: str | None = Field(default=None, max_length=4000)


class AddAssessmentItemRequest(ApiModel):
    challenge_version_id: UUID
    weight: Decimal = Field(gt=0, le=Decimal("1000"))
    mandatory: bool = True


class CreateEventRequest(ApiModel):
    challenge_version_id: UUID | None = None
    assessment_id: UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    duration_seconds: int = Field(default=3600, ge=60, le=86400)
    mode: Literal["asynchronous", "live"] = "asynchronous"
    window_start: datetime
    window_end: datetime

    @model_validator(mode="after")
    def require_one_source(self) -> CreateEventRequest:
        if (self.challenge_version_id is None) == (self.assessment_id is None):
            raise ValueError("provide exactly one of challengeVersionId or assessmentId")
        if self.challenge_version_id is not None and not self.title:
            raise ValueError("title is required when scheduling a single challenge version")
        if self.window_end <= self.window_start:
            raise ValueError("windowEnd must be after windowStart")
        return self


class CancelEventRequest(ApiModel):
    cancel_in_progress: bool = False


class RescheduleEventRequest(ApiModel):
    window_start: datetime
    window_end: datetime

    @model_validator(mode="after")
    def window_order(self) -> RescheduleEventRequest:
        if self.window_end <= self.window_start:
            raise ValueError("windowEnd must be after windowStart")
        return self


class CreateInvitationRequest(ApiModel):
    event_id: UUID
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    accommodation_seconds: int = Field(default=0, ge=0, le=86400)


class BatchInvitationRow(ApiModel):
    email: str = Field(min_length=1, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    accommodation_seconds: int = Field(default=0, ge=0, le=86400)


class BatchInvitationRequest(ApiModel):
    event_id: UUID
    rows: list[BatchInvitationRow] = Field(min_length=1, max_length=100)


class StartAttemptRequest(ApiModel):
    assignment_id: UUID


class PatchAssignmentRequest(ApiModel):
    accommodation_seconds: int = Field(ge=0, le=86400)


class SaveDraftRequest(ApiModel):
    draft: dict[str, Any]
    draft_version: int = Field(ge=0, le=1_000_000)


class ManualReviewRequest(ApiModel):
    attempt_id: UUID
    item_id: UUID
    criterion_id: UUID | None = None
    score: Decimal = Field(ge=0, le=Decimal("1000"))
    comments: str = Field(default="", max_length=5000)


class FollowUpNoteRequest(ApiModel):
    body: str = Field(min_length=1, max_length=4000)


class PublishReportRequest(ApiModel):
    included_review_ids: list[UUID] = Field(default_factory=list, max_length=100)


class ObservationRequest(ApiModel):
    enabled: bool


class WorkspaceRequest(ApiModel):
    spec: dict[str, Any] = Field(default_factory=dict)


class OrganizationBranding(ApiModel):
    logo_asset_id: UUID | None = None
    accent_color: str = Field(default="", max_length=7)
    candidate_facing_name: str = Field(default="", max_length=200)

    @field_validator("accent_color")
    @classmethod
    def accent_is_hex_or_empty(cls, value: str) -> str:
        if value == "" or _ACCENT.fullmatch(value):
            return value
        raise ValueError("accent color must be #RRGGBB or empty")

    @field_validator("candidate_facing_name")
    @classmethod
    def name_has_no_html(cls, value: str) -> str:
        if _HTML.search(value):
            raise ValueError("branding cannot store HTML")
        return value


class OrganizationQuotas(ApiModel):
    members: int | None = Field(default=None, ge=0, le=1_000_000)
    active_attempts: int | None = Field(default=None, ge=0, le=1_000_000)
    workspace_slots: int | None = Field(default=None, ge=0, le=1_000_000)


class PatchOrganizationRequest(ApiModel):
    version: int = Field(ge=1, le=1_000_000)
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    retention_auto_delete: bool | None = None
    region: str | None = Field(default=None, min_length=1, max_length=64)
    invitation_ttl_hours: int | None = Field(default=None, ge=1, le=720)
    quotas: OrganizationQuotas | None = None
    branding: OrganizationBranding | None = None
    privacy_notice_url: str | None = Field(default=None, max_length=PRIVACY_NOTICE_URL_MAX)
    lawful_basis_note: str | None = Field(default=None, max_length=LAWFUL_BASIS_NOTE_MAX)

    @field_validator("region")
    @classmethod
    def region_is_a_label(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not _REGION.fullmatch(value):
            raise ValueError("region must be a recorded label")
        return value

    @field_validator("privacy_notice_url")
    @classmethod
    def privacy_url_is_http_or_empty(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value
        if not _PRIVACY_URL.fullmatch(value):
            raise ValueError("privacyNoticeUrl must be an http or https URL")
        return value

    @field_validator("lawful_basis_note")
    @classmethod
    def lawful_note_has_no_html(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if _HTML.search(value):
            raise ValueError("lawfulBasisNote cannot store HTML")
        return value

    @field_validator("branding")
    @classmethod
    def branding_is_bounded(cls, value: OrganizationBranding | None) -> OrganizationBranding | None:
        if value is None:
            return value
        encoded = json.dumps(value.model_dump(mode="json", by_alias=True), separators=(",", ":"))
        if len(encoded.encode()) > BRANDING_MAX_BYTES:
            raise ValueError("branding exceeds the size limit")
        return value


class OrganizationResponse(ApiModel):
    id: UUID
    slug: str
    name: str
    status: str
    region: str
    retention_days: int | None
    retention_auto_delete: bool
    invitation_ttl_hours: int | None
    branding: dict[str, Any]
    quotas: dict[str, Any]
    privacy_notice_url: str
    lawful_basis_note: str
    version: int


class CandidateHoldResponse(ApiModel):
    candidate_id: UUID
    legal_hold: bool


class CreateMemberInvitationRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    roles: list[str] = Field(min_length=1, max_length=5)


class MemberRolesRequest(ApiModel):
    roles: list[str] = Field(min_length=1, max_length=5)


class SuspendMemberRequest(ApiModel):
    reason: str | None = Field(default=None, max_length=500)


class StaffInvitationLoginRequest(ApiModel):
    token: str = Field(min_length=1, max_length=512)


class CreateCandidateRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=200)
    job_position_id: UUID | None = None


class PatchCandidateRequest(ApiModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    job_position_id: UUID | None = None


class CreatePositionRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    status: str = Field(default="open", max_length=32)


class AuditVerifyRequest(ApiModel):
    from_seq: int | None = Field(default=None, ge=1)


class CreateTeamRequest(ApiModel):
    name: str = Field(min_length=1, max_length=200)


class AddTeamMemberRequest(ApiModel):
    membership_id: UUID


class CreateOrganizationRequest(ApiModel):
    slug: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)


class BreakGlassRequest(ApiModel):
    organization_id: UUID
    reason: str = Field(min_length=8, max_length=500)
    # Omitted: the configured maximum, BREAK_GLASS_MAX_MINUTES (30 by default). The service enforces that maximum.
    duration_minutes: int | None = Field(default=None, ge=1, le=60)
