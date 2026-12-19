"""Challenge version reads. Confidential fields stay with authors and solution readers."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.challenges.types import public_projection
from skillforge.errors import NotFound
from skillforge.services import require


def _confidential(principal: dict[str, Any]) -> bool:
    held = principal["permissions"]
    return "challenges.write" in held or "challenges.solutions.read" in held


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
