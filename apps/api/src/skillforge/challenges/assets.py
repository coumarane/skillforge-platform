"""Challenge asset upload and authorized download."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.challenges import storage
from skillforge.errors import Conflict, NotFound, PayloadTooLarge, ValidationFailed
from skillforge.ids import uuid7
from skillforge.services import audit, require, require_any


def describe(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "challengeVersionId": str(row["challenge_version_id"]),
        "kind": row["kind"],
        "visibility": row["visibility"],
        "mediaType": row["media_type"],
        "byteSize": row["byte_size"],
        "checksumSha256": row["checksum_sha256"],
    }


def upload_asset(
    session: Session,
    principal: dict[str, Any],
    *,
    version_id: UUID,
    kind: str,
    media_type: str,
    body: bytes,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "challenges.write")
    if kind not in storage.PUBLIC_KINDS | storage.CONFIDENTIAL_KINDS:
        raise ValidationFailed("unknown asset kind")
    if media_type not in storage.ALLOWED_MEDIA_TYPES:
        raise ValidationFailed("media type is not allowed")
    if not body:
        raise ValidationFailed("asset body is empty")
    if len(body) > storage.MAX_ASSET_BYTES:
        raise PayloadTooLarge("asset exceeds 20 MiB")
    version = session.execute(text("SELECT * FROM challenge_versions WHERE id = :id"), {"id": version_id}).mappings().first()
    if version is None:
        raise NotFound("challenge version not found")
    if version["state"] not in {"draft", "in_review"}:
        raise Conflict("assets can be added only while the version is mutable")
    asset_id = uuid7()
    visibility = storage.visibility_for(kind)
    bucket = storage.bucket_for(kind)
    key = storage.object_key(
        organization_id=str(principal["organization_id"]),
        version_id=str(version_id),
        visibility=visibility,
        asset_id=str(asset_id),
    )
    digest = hashlib.sha256(body).hexdigest()
    storage.put_object(bucket=bucket, key=key, body=body, media_type=media_type)
    session.execute(
        text(
            """
            INSERT INTO challenge_assets (
              id, challenge_version_id, organization_id, visibility, kind, bucket, object_key,
              checksum_sha256, media_type, byte_size
            ) VALUES (
              :id, :version_id, :organization_id, :visibility, :kind, :bucket, :object_key,
              :checksum, :media_type, :byte_size
            )
            """
        ),
        {
            "id": asset_id,
            "version_id": version_id,
            "organization_id": principal["organization_id"],
            "visibility": visibility,
            "kind": kind,
            "bucket": bucket,
            "object_key": key,
            "checksum": digest,
            "media_type": media_type,
            "byte_size": len(body),
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.asset_upload",
        resource_type="challenge_asset",
        resource_id=str(asset_id),
        correlation_id=correlation_id,
        metadata={"kind": kind, "visibility": visibility},
    )
    row = session.execute(text("SELECT * FROM challenge_assets WHERE id = :id"), {"id": asset_id}).mappings().one()
    return describe(dict(row))


def download_asset(session: Session, principal: dict[str, Any], asset_id: UUID) -> tuple[dict[str, Any], bytes]:
    require_any(principal, ("challenges.read", "attempts.take"))
    row = session.execute(text("SELECT * FROM challenge_assets WHERE id = :id"), {"id": asset_id}).mappings().first()
    if row is None:
        raise NotFound("asset not found")
    if row["visibility"] == "confidential" and "challenges.solutions.read" not in principal["permissions"]:
        raise NotFound("asset not found")
    if principal["candidate_id"] is not None:
        if row["visibility"] != "public":
            raise NotFound("asset not found")
        owned = session.execute(
            text(
                """
                SELECT 1
                FROM attempts a
                JOIN attempt_items i ON i.attempt_id = a.id
                WHERE a.candidate_id = :candidate_id
                  AND i.challenge_version_id = :version_id
                LIMIT 1
                """
            ),
            {"candidate_id": principal["candidate_id"], "version_id": row["challenge_version_id"]},
        ).first()
        if owned is None:
            raise NotFound("asset not found")
    body = storage.get_object(bucket=row["bucket"], key=row["object_key"])
    return describe(dict(row)), body
