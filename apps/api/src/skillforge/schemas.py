"""Pydantic request models for the existing API routes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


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


class CreateChallengeRequest(ApiModel):
    slug: str = Field(min_length=1, max_length=80)
    type: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    instructions_markdown: str = Field(default="", max_length=20000)
    difficulty: Literal["beginner", "intermediate", "advanced", "expert"] = "intermediate"
    options: list[ChallengeOption] = Field(default_factory=list, max_length=50)
    correct_option_ids: list[str] = Field(default_factory=list, max_length=50)
    scoring: str = Field(default="all_or_nothing", max_length=64)
    rubric_max: Decimal = Field(default=Decimal("1"), gt=0, le=Decimal("1000"))


class CreateEventRequest(ApiModel):
    challenge_version_id: UUID
    title: str = Field(min_length=1, max_length=200)
    duration_seconds: int = Field(default=3600, ge=60, le=86400)
    window_start: datetime
    window_end: datetime


class CreateInvitationRequest(ApiModel):
    event_id: UUID
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    accommodation_seconds: int = Field(default=0, ge=0, le=86400)


class StartAttemptRequest(ApiModel):
    assignment_id: UUID


class SaveDraftRequest(ApiModel):
    draft: dict[str, Any]
    draft_version: int = Field(ge=0, le=1_000_000)


class ManualReviewRequest(ApiModel):
    attempt_id: UUID
    item_id: UUID
    score: Decimal = Field(ge=0, le=Decimal("1000"))
    comments: str = Field(default="", max_length=5000)


class ObservationRequest(ApiModel):
    enabled: bool


class WorkspaceRequest(ApiModel):
    spec: dict[str, Any] = Field(default_factory=dict)
