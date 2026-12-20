"""Challenge version reads and lifecycle. Confidential fields stay with authors and solution readers."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.challenges import storage
from skillforge.challenges.markup import reject_html
from skillforge.challenges.types import get as challenge_type
from skillforge.challenges.types import public_projection
from skillforge.errors import Conflict, NotFound, ValidationFailed
from skillforge.ids import uuid7
from skillforge.services import audit, require


def _confidential(principal: dict[str, Any]) -> bool:
    held = principal["permissions"]
    return "challenges.write" in held or "challenges.solutions.read" in held


def list_challenges(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "challenges.read")
    if principal["candidate_id"] is not None or principal["organization_id"] is None:
        raise NotFound("not found")
    rows = (
        session.execute(
            text(
                """
                SELECT c.id, c.slug, v.id AS version_id, v.title, v.type_key, v.state, v.version_number
                FROM challenges c
                JOIN LATERAL (
                  SELECT id, title, type_key, state, version_number
                  FROM challenge_versions
                  WHERE challenge_id = c.id
                  ORDER BY version_number DESC
                  LIMIT 1
                ) v ON true
                WHERE c.organization_id = :organization_id
                ORDER BY c.slug, c.id
                LIMIT 50
                """
            ),
            {"organization_id": principal["organization_id"]},
        )
        .mappings()
        .all()
    )
    return {
        "data": [
            {
                "id": str(row["id"]),
                "slug": row["slug"],
                "title": row["title"],
                "type": row["type_key"],
                "state": row["state"],
                "versionId": str(row["version_id"]),
                "versionNumber": row["version_number"],
            }
            for row in rows
        ],
        "page": {"nextCursor": None, "limit": 50},
    }


def get_challenge(session: Session, principal: dict[str, Any], challenge_id: UUID) -> dict[str, Any]:
    require(principal, "challenges.read")
    if principal["candidate_id"] is not None or principal["organization_id"] is None:
        raise NotFound("not found")
    challenge = (
        session.execute(
            text("SELECT id, slug, category_id FROM challenges WHERE id = :id AND organization_id = :organization_id"),
            {"id": challenge_id, "organization_id": principal["organization_id"]},
        )
        .mappings()
        .first()
    )
    if challenge is None:
        raise NotFound("not found")
    versions = (
        session.execute(
            text(
                """
                SELECT id, version_number, state, type_key, title
                FROM challenge_versions
                WHERE challenge_id = :id
                ORDER BY version_number DESC
                """
            ),
            {"id": challenge_id},
        )
        .mappings()
        .all()
    )
    return {
        "id": str(challenge["id"]),
        "slug": challenge["slug"],
        "categoryId": str(challenge["category_id"]) if challenge["category_id"] else None,
        "versions": [
            {
                "id": str(row["id"]),
                "versionNumber": row["version_number"],
                "state": row["state"],
                "type": row["type_key"],
                "title": row["title"],
            }
            for row in versions
        ],
    }


def update_version(
    session: Session,
    principal: dict[str, Any],
    version_id: UUID,
    *,
    version: int,
    title: str | None,
    instructions: str | None,
    difficulty: str | None,
    estimated_duration_seconds: int | None,
    options: list[dict[str, str]] | None,
    correct_option_ids: list[str] | None,
    scoring: str | None,
    penalize_extra: bool | None,
    rubric_max: Decimal | None,
    skills: list[str] | None,
    tags: list[str] | None,
    criteria: list[dict[str, Any]] | None,
    author_notes: str | None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "challenges.write")
    current = _version(session, version_id)
    if current["state"] not in {"draft", "in_review"}:
        raise Conflict("only a draft or in-review version can be changed")
    if current["version"] != version:
        raise Conflict("version conflict")
    next_title = title if title is not None else current["title"]
    next_instructions = instructions if instructions is not None else current["instructions_markdown"]
    next_difficulty = difficulty if difficulty is not None else current["difficulty"]
    next_duration = estimated_duration_seconds if estimated_duration_seconds is not None else current["estimated_duration_seconds"]
    reject_html(next_instructions, field="/instructionsMarkdown")
    if author_notes is not None:
        reject_html(author_notes, field="/authorNotes")
    stored_criteria = (
        session.execute(
            text(
                """
                SELECT key, name, weight, max_score, strategy_key, configuration
                FROM evaluation_criteria WHERE challenge_version_id = :id ORDER BY key
                """
            ),
            {"id": version_id},
        )
        .mappings()
        .all()
    )
    first_config = (stored_criteria[0]["configuration"] or {}) if stored_criteria else {}
    public = current["configuration"] or {}
    next_options = options if options is not None else list(public.get("options") or [])
    if correct_option_ids is not None:
        next_correct = correct_option_ids
    elif current["type_key"] == "true_false":
        stored_ids = first_config.get("correctOptionIds") or []
        next_correct = stored_ids
    else:
        next_correct = list(first_config.get("correctOptionIds") or [])
    next_scoring = (
        scoring
        if scoring is not None
        else str(first_config.get("scoring") or ("manual" if current["type_key"] in {"free_text", "scenario"} else "all_or_nothing"))
    )
    next_penalize = penalize_extra if penalize_extra is not None else bool(first_config.get("penalizeExtra"))
    next_rubric = rubric_max if rubric_max is not None else Decimal(str(stored_criteria[0]["max_score"] if stored_criteria else "1"))
    next_author_notes = author_notes if author_notes is not None else str(first_config.get("authorNotes") or "")
    if criteria is not None:
        next_criteria = criteria
    elif current["type_key"] in {"free_text", "scenario"} and stored_criteria and stored_criteria[0]["key"] != "correctness":
        next_criteria = [
            {
                "key": row["key"],
                "name": row["name"],
                "weight": row["weight"],
                "max_score": row["max_score"],
                "notes": (row["configuration"] or {}).get("notes") or "",
            }
            for row in stored_criteria
        ]
    else:
        next_criteria = []
    for index, option in enumerate(next_options):
        reject_html(option.get("markdown") or "", field=f"/options/{index}/markdown")
    from skillforge.services import _attach_skills_and_tags, _rubric_rows

    spec = challenge_type(current["type_key"])
    configuration = spec.authoring_payload(
        options=next_options,
        correct_option_ids=next_correct,
        scoring=next_scoring,
        penalize_extra=next_penalize,
    )
    parsed = spec.parse_config(configuration)
    stored = parsed.model_dump(mode="json", by_alias=True)
    public_config = spec.public_projection(stored)
    drafts = spec.default_criteria(stored, next_rubric)
    if not drafts:
        raise ValidationFailed("at least one criterion is required")
    strategy = drafts[0].strategy_key
    rubric_rows = _rubric_rows(strategy, drafts, next_criteria, next_author_notes)
    maximum = sum((row["max_score"] for row in rubric_rows), Decimal("0"))
    updated = session.execute(
        text(
            """
            UPDATE challenge_versions SET
              title = :title,
              instructions_markdown = :instructions,
              difficulty = :difficulty,
              estimated_duration_seconds = :duration,
              max_score = :max_score,
              configuration = CAST(:configuration AS jsonb),
              version = version + 1,
              updated_at = now()
            WHERE id = :id AND version = :version AND state IN ('draft', 'in_review')
            RETURNING id
            """
        ),
        {
            "id": version_id,
            "version": version,
            "title": next_title,
            "instructions": next_instructions,
            "difficulty": next_difficulty,
            "duration": next_duration,
            "max_score": maximum,
            "configuration": json.dumps(public_config),
        },
    ).first()
    if updated is None:
        raise Conflict("version conflict")
    session.execute(text("DELETE FROM evaluation_criteria WHERE challenge_version_id = :id"), {"id": version_id})
    for row in rubric_rows:
        session.execute(
            text(
                """
                INSERT INTO evaluation_criteria (
                  id, challenge_version_id, organization_id, key, name, weight, max_score,
                  strategy_key, required, configuration
                ) VALUES (
                  :id, :version_id, :organization_id, :key, :name, :weight, :max_score,
                  :strategy_key, true, CAST(:configuration AS jsonb)
                )
                """
            ),
            {
                "id": uuid7(),
                "version_id": version_id,
                "organization_id": principal["organization_id"],
                "key": row["key"],
                "name": row["name"],
                "weight": row["weight"],
                "max_score": row["max_score"],
                "strategy_key": strategy,
                "configuration": json.dumps(row["configuration"]),
            },
        )
    if skills is not None:
        session.execute(text("DELETE FROM challenge_version_skills WHERE challenge_version_id = :id"), {"id": version_id})
        _attach_skills_and_tags(session, principal["organization_id"], version_id, skills, [])
    if tags is not None:
        session.execute(text("DELETE FROM challenge_version_tags WHERE challenge_version_id = :id"), {"id": version_id})
        _attach_skills_and_tags(session, principal["organization_id"], version_id, [], tags)
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.update",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return get_version(session, principal, version_id)


def preview_version(session: Session, principal: dict[str, Any], version_id: UUID) -> dict[str, Any]:
    require(principal, "challenges.write")
    version = session.execute(text("SELECT * FROM challenge_versions WHERE id = :id"), {"id": version_id}).mappings().first()
    if version is None:
        raise NotFound("challenge version not found")
    assets = [
        {
            "id": str(row["id"]),
            "kind": row["kind"],
            "visibility": row["visibility"],
            "mediaType": row["media_type"],
            "byteSize": row["byte_size"],
        }
        for row in session.execute(
            text(
                """
                SELECT id, kind, visibility, media_type, byte_size
                FROM challenge_assets
                WHERE challenge_version_id = :id AND visibility = 'public'
                ORDER BY created_at, id
                """
            ),
            {"id": version_id},
        ).mappings()
    ]
    body = {
        "id": str(version["id"]),
        "type": version["type_key"],
        "title": version["title"],
        "instructionsMarkdown": version["instructions_markdown"],
        "publicConfig": public_projection(version["type_key"], version["configuration"] or {}),
        "assets": assets,
    }
    encoded = json.dumps(body)
    if "correctOptionIds" in encoded:
        raise RuntimeError("preview leaked an answer key")
    return body


def get_version(session: Session, principal: dict[str, Any], version_id: UUID) -> dict[str, Any]:
    require(principal, "challenges.read")
    version = session.execute(text("SELECT * FROM challenge_versions WHERE id = :id"), {"id": version_id}).mappings().first()
    if version is None:
        raise NotFound("challenge version not found")
    challenge = (
        session.execute(
            text(
                """
            SELECT c.category_id, cat.name AS category_name
            FROM challenges c
            LEFT JOIN challenge_categories cat ON cat.id = c.category_id
            WHERE c.id = :id
            """
            ),
            {"id": version["challenge_id"]},
        )
        .mappings()
        .first()
    )
    skills = [
        row["key"]
        for row in session.execute(
            text(
                """
                SELECT s.key FROM challenge_version_skills cvs
                JOIN skills s ON s.id = cvs.skill_id
                WHERE cvs.challenge_version_id = :id
                ORDER BY s.key
                """
            ),
            {"id": version_id},
        ).mappings()
    ]
    tags = [
        row["name"]
        for row in session.execute(
            text(
                """
                SELECT t.name FROM challenge_version_tags cvt
                JOIN tags t ON t.id = cvt.tag_id
                WHERE cvt.challenge_version_id = :id
                ORDER BY t.name
                """
            ),
            {"id": version_id},
        ).mappings()
    ]
    body: dict[str, Any] = {
        "id": str(version["id"]),
        "challengeId": str(version["challenge_id"]),
        "state": version["state"],
        "type": version["type_key"],
        "title": version["title"],
        "difficulty": version["difficulty"],
        "estimatedDurationSeconds": version["estimated_duration_seconds"],
        "maxScore": float(version["max_score"]),
        "categoryId": str(challenge["category_id"]) if challenge and challenge["category_id"] else None,
        "categoryName": challenge["category_name"] if challenge else None,
        "instructionsMarkdown": version["instructions_markdown"],
        "publicConfig": public_projection(version["type_key"], version["configuration"] or {}),
        "skills": skills,
        "tags": tags,
        "prerequisites": list_prerequisites(session, version_id),
        "assets": _version_assets(session, version_id, confidential=_confidential(principal)),
        "version": version["version"],
    }
    if _confidential(principal):
        criteria = (
            session.execute(
                text(
                    """
                    SELECT key, name, weight, max_score, strategy_key, configuration
                    FROM evaluation_criteria WHERE challenge_version_id = :id ORDER BY key
                    """
                ),
                {"id": version_id},
            )
            .mappings()
            .all()
        )
        confidential: dict[str, Any] = {}
        described = []
        for row in criteria:
            configuration = row["configuration"] or {}
            confidential.update({key: value for key, value in configuration.items() if key not in {"notes", "authorNotes"}})
            described.append(
                {
                    "key": row["key"],
                    "name": row["name"],
                    "weight": float(row["weight"]),
                    "maxScore": float(row["max_score"]),
                    "strategyKey": row["strategy_key"],
                    "notes": configuration.get("notes") or "",
                }
            )
        if any((row["configuration"] or {}).get("authorNotes") for row in criteria):
            confidential["authorNotes"] = next(
                (row["configuration"] or {}).get("authorNotes") for row in criteria if (row["configuration"] or {}).get("authorNotes")
            )
        body["configuration"] = confidential
        body["criteria"] = described
    return body


def _version_assets(session: Session, version_id: UUID, *, confidential: bool) -> list[dict[str, Any]]:
    from skillforge.challenges.assets import describe

    statement = (
        """
        SELECT * FROM challenge_assets
        WHERE challenge_version_id = :id
        ORDER BY created_at, id
        """
        if confidential
        else """
        SELECT * FROM challenge_assets
        WHERE challenge_version_id = :id AND visibility = 'public'
        ORDER BY created_at, id
        """
    )
    rows = session.execute(text(statement), {"id": version_id}).mappings()
    return [describe(dict(row)) for row in rows]


def list_prerequisites(session: Session, version_id: UUID) -> list[str]:
    return [
        str(row["prerequisite_version_id"])
        for row in session.execute(
            text(
                """
                SELECT prerequisite_version_id FROM challenge_prerequisites
                WHERE challenge_version_id = :id
                ORDER BY prerequisite_version_id
                """
            ),
            {"id": version_id},
        ).mappings()
    ]


def _would_cycle(session: Session, version_id: UUID, prerequisite_ids: list[UUID]) -> bool:
    graph: dict[UUID, list[UUID]] = {}
    for row in session.execute(text("SELECT challenge_version_id, prerequisite_version_id FROM challenge_prerequisites")).mappings():
        source = row["challenge_version_id"]
        if source == version_id:
            continue
        graph.setdefault(source, []).append(row["prerequisite_version_id"])
    graph[version_id] = list(prerequisite_ids)
    stack = list(prerequisite_ids)
    seen: set[UUID] = set()
    while stack:
        current = stack.pop()
        if current == version_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(graph.get(current, []))
    return False


def replace_prerequisites(
    session: Session,
    principal: dict[str, Any],
    version_id: UUID,
    prerequisite_version_ids: list[UUID],
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "challenges.write")
    version = _version(session, version_id)
    if version["state"] not in {"draft", "in_review"}:
        raise Conflict("only a draft or in-review version can change prerequisites")
    unique_ids = list(dict.fromkeys(prerequisite_version_ids))
    if version_id in unique_ids:
        raise ValidationFailed("a version cannot require itself")
    for prerequisite_id in unique_ids:
        prerequisite = (
            session.execute(
                text("SELECT id, state FROM challenge_versions WHERE id = :id"),
                {"id": prerequisite_id},
            )
            .mappings()
            .first()
        )
        if prerequisite is None:
            raise NotFound("challenge version not found")
        if prerequisite["state"] != "published":
            raise ValidationFailed("only a published challenge version can be a prerequisite")
    if _would_cycle(session, version_id, unique_ids):
        raise ValidationFailed("prerequisites cannot form a cycle")
    session.execute(text("DELETE FROM challenge_prerequisites WHERE challenge_version_id = :id"), {"id": version_id})
    for prerequisite_id in unique_ids:
        session.execute(
            text(
                """
                INSERT INTO challenge_prerequisites (
                  challenge_version_id, prerequisite_version_id, organization_id
                ) VALUES (:version_id, :prerequisite_id, :organization_id)
                """
            ),
            {
                "version_id": version_id,
                "prerequisite_id": prerequisite_id,
                "organization_id": principal["organization_id"],
            },
        )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.prerequisites",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return get_version(session, principal, version_id)


def _copy_prerequisites(session: Session, *, new_id: UUID, old_id: UUID) -> None:
    session.execute(
        text(
            """
            INSERT INTO challenge_prerequisites (challenge_version_id, prerequisite_version_id, organization_id)
            SELECT :new_id, prerequisite_version_id, organization_id
            FROM challenge_prerequisites WHERE challenge_version_id = :old_id
            """
        ),
        {"new_id": new_id, "old_id": old_id},
    )


def _version(session: Session, version_id: UUID) -> dict[str, Any]:
    row = session.execute(text("SELECT * FROM challenge_versions WHERE id = :id"), {"id": version_id}).mappings().first()
    if row is None:
        raise NotFound("challenge version not found")
    return dict(row)


def submit_review(session: Session, principal: dict[str, Any], version_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "challenges.write")
    version = _version(session, version_id)
    if version["state"] != "draft":
        raise Conflict("only a draft can be submitted for review")
    session.execute(
        text("UPDATE challenge_versions SET state = 'in_review', updated_at = now() WHERE id = :id AND state = 'draft'"),
        {"id": version_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.submit_review",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return {"versionId": str(version_id), "state": "in_review"}


def archive_version(session: Session, principal: dict[str, Any], version_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "challenges.publish")
    version = _version(session, version_id)
    if version["state"] != "published":
        raise Conflict("only a published version can be archived")
    session.execute(
        text("UPDATE challenge_versions SET state = 'archived', updated_at = now() WHERE id = :id AND state = 'published'"),
        {"id": version_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.archive",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return {"versionId": str(version_id), "state": "archived"}


def draft_new_version(session: Session, principal: dict[str, Any], challenge_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "challenges.write")
    challenge = session.execute(text("SELECT * FROM challenges WHERE id = :id"), {"id": challenge_id}).mappings().first()
    if challenge is None:
        raise NotFound("challenge not found")
    open_draft = session.execute(
        text("SELECT id FROM challenge_versions WHERE challenge_id = :id AND state IN ('draft', 'in_review')"),
        {"id": challenge_id},
    ).first()
    if open_draft is not None:
        raise Conflict("a draft or in-review version already exists")
    source = (
        session.execute(
            text(
                """
            SELECT * FROM challenge_versions
            WHERE challenge_id = :id AND state IN ('published', 'archived')
            ORDER BY version_number DESC
            LIMIT 1
            """
            ),
            {"id": challenge_id},
        )
        .mappings()
        .first()
    )
    if source is None:
        raise Conflict("a published version is required before drafting a new one")
    version_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO challenge_versions (
              id, challenge_id, organization_id, version_number, state, type_key, type_version, title,
              difficulty, estimated_duration_seconds, max_score, instructions_markdown, configuration
            ) VALUES (
              :id, :challenge_id, :organization_id, :version_number, 'draft', :type_key, :type_version, :title,
              :difficulty, :duration, :max_score, :instructions, CAST(:configuration AS jsonb)
            )
            """
        ),
        {
            "id": version_id,
            "challenge_id": challenge_id,
            "organization_id": principal["organization_id"],
            "version_number": int(source["version_number"]) + 1,
            "type_key": source["type_key"],
            "type_version": source["type_version"],
            "title": source["title"],
            "difficulty": source["difficulty"],
            "duration": source["estimated_duration_seconds"],
            "max_score": source["max_score"],
            "instructions": source["instructions_markdown"],
            "configuration": json.dumps(source["configuration"] or {}),
        },
    )
    criteria = (
        session.execute(
            text("SELECT * FROM evaluation_criteria WHERE challenge_version_id = :id"),
            {"id": source["id"]},
        )
        .mappings()
        .all()
    )
    for criterion in criteria:
        session.execute(
            text(
                """
                INSERT INTO evaluation_criteria (
                  id, challenge_version_id, organization_id, key, name, weight, max_score,
                  strategy_key, required, configuration
                ) VALUES (
                  :id, :version_id, :organization_id, :key, :name, :weight, :max_score,
                  :strategy_key, :required, CAST(:configuration AS jsonb)
                )
                """
            ),
            {
                "id": uuid7(),
                "version_id": version_id,
                "organization_id": principal["organization_id"],
                "key": criterion["key"],
                "name": criterion["name"],
                "weight": criterion["weight"],
                "max_score": criterion["max_score"],
                "strategy_key": criterion["strategy_key"],
                "required": criterion["required"],
                "configuration": json.dumps(criterion["configuration"] or {}),
            },
        )
    session.execute(
        text(
            """
            INSERT INTO challenge_version_skills (challenge_version_id, skill_id, organization_id)
            SELECT :new_id, skill_id, organization_id FROM challenge_version_skills WHERE challenge_version_id = :old_id
            """
        ),
        {"new_id": version_id, "old_id": source["id"]},
    )
    session.execute(
        text(
            """
            INSERT INTO challenge_version_tags (challenge_version_id, tag_id, organization_id)
            SELECT :new_id, tag_id, organization_id FROM challenge_version_tags WHERE challenge_version_id = :old_id
            """
        ),
        {"new_id": version_id, "old_id": source["id"]},
    )
    _copy_prerequisites(session, new_id=version_id, old_id=source["id"])
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.draft",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return {"challengeId": str(challenge_id), "versionId": str(version_id), "state": "draft"}


def _copy_slug(session: Session, organization_id: UUID, slug: str) -> str:
    base = f"{slug}-copy"[:80]
    candidate = base
    suffix = 2
    while session.execute(
        text("SELECT 1 FROM challenges WHERE organization_id = :organization_id AND slug = :slug"),
        {"organization_id": organization_id, "slug": candidate},
    ).first():
        tail = f"-{suffix}"
        candidate = f"{base[: 80 - len(tail)]}{tail}"
        suffix += 1
    return candidate


def duplicate_challenge(session: Session, principal: dict[str, Any], challenge_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "challenges.write")
    challenge = session.execute(text("SELECT * FROM challenges WHERE id = :id"), {"id": challenge_id}).mappings().first()
    if challenge is None:
        raise NotFound("challenge not found")
    source = (
        session.execute(
            text(
                """
                SELECT * FROM challenge_versions
                WHERE challenge_id = :id AND state IN ('published', 'archived')
                ORDER BY version_number DESC
                LIMIT 1
                """
            ),
            {"id": challenge_id},
        )
        .mappings()
        .first()
    )
    if source is None:
        raise Conflict("a published version is required before duplicating")
    new_challenge_id = uuid7()
    version_id = uuid7()
    organization_id = principal["organization_id"]
    session.execute(
        text(
            """
            INSERT INTO challenges (id, organization_id, slug, category_id)
            VALUES (:id, :organization_id, :slug, :category_id)
            """
        ),
        {
            "id": new_challenge_id,
            "organization_id": organization_id,
            "slug": _copy_slug(session, organization_id, challenge["slug"]),
            "category_id": challenge["category_id"],
        },
    )
    session.execute(
        text(
            """
            INSERT INTO challenge_versions (
              id, challenge_id, organization_id, version_number, state, type_key, type_version, title,
              difficulty, estimated_duration_seconds, max_score, instructions_markdown, configuration
            ) VALUES (
              :id, :challenge_id, :organization_id, 1, 'draft', :type_key, :type_version, :title,
              :difficulty, :duration, :max_score, :instructions, CAST(:configuration AS jsonb)
            )
            """
        ),
        {
            "id": version_id,
            "challenge_id": new_challenge_id,
            "organization_id": organization_id,
            "type_key": source["type_key"],
            "type_version": source["type_version"],
            "title": source["title"],
            "difficulty": source["difficulty"],
            "duration": source["estimated_duration_seconds"],
            "max_score": source["max_score"],
            "instructions": source["instructions_markdown"],
            "configuration": json.dumps(source["configuration"] or {}),
        },
    )
    criteria = session.execute(
        text("SELECT * FROM evaluation_criteria WHERE challenge_version_id = :id"),
        {"id": source["id"]},
    ).mappings()
    for criterion in criteria:
        session.execute(
            text(
                """
                INSERT INTO evaluation_criteria (
                  id, challenge_version_id, organization_id, key, name, weight, max_score,
                  strategy_key, required, configuration
                ) VALUES (
                  :id, :version_id, :organization_id, :key, :name, :weight, :max_score,
                  :strategy_key, :required, CAST(:configuration AS jsonb)
                )
                """
            ),
            {
                "id": uuid7(),
                "version_id": version_id,
                "organization_id": organization_id,
                "key": criterion["key"],
                "name": criterion["name"],
                "weight": criterion["weight"],
                "max_score": criterion["max_score"],
                "strategy_key": criterion["strategy_key"],
                "required": criterion["required"],
                "configuration": json.dumps(criterion["configuration"] or {}),
            },
        )
    session.execute(
        text(
            """
            INSERT INTO challenge_version_skills (challenge_version_id, skill_id, organization_id)
            SELECT :new_id, skill_id, organization_id FROM challenge_version_skills WHERE challenge_version_id = :old_id
            """
        ),
        {"new_id": version_id, "old_id": source["id"]},
    )
    session.execute(
        text(
            """
            INSERT INTO challenge_version_tags (challenge_version_id, tag_id, organization_id)
            SELECT :new_id, tag_id, organization_id FROM challenge_version_tags WHERE challenge_version_id = :old_id
            """
        ),
        {"new_id": version_id, "old_id": source["id"]},
    )
    _copy_prerequisites(session, new_id=version_id, old_id=source["id"])
    assets = session.execute(
        text("SELECT * FROM challenge_assets WHERE challenge_version_id = :id"),
        {"id": source["id"]},
    ).mappings()
    for asset in assets:
        asset_id = uuid7()
        key = storage.object_key(
            organization_id=str(organization_id),
            version_id=str(version_id),
            visibility=asset["visibility"],
            asset_id=str(asset_id),
        )
        body = storage.get_object(bucket=asset["bucket"], key=asset["object_key"])
        storage.put_object(bucket=asset["bucket"], key=key, body=body, media_type=asset["media_type"])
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
                "organization_id": organization_id,
                "visibility": asset["visibility"],
                "kind": asset["kind"],
                "bucket": asset["bucket"],
                "object_key": key,
                "checksum": asset["checksum_sha256"],
                "media_type": asset["media_type"],
                "byte_size": asset["byte_size"],
            },
        )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="challenge.duplicate",
        resource_type="challenge",
        resource_id=str(new_challenge_id),
        correlation_id=correlation_id,
    )
    return {"challengeId": str(new_challenge_id), "versionId": str(version_id), "state": "draft"}
