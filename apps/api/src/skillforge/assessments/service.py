"""Assessment templates. Only published challenge versions attach."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.errors import Conflict, NotFound, ValidationFailed
from skillforge.ids import uuid7
from skillforge.services import audit, create_event_with_item, require


def _one(session: Session, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = session.execute(text(sql), params).mappings().first()
    return dict(row) if row is not None else None


def describe_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "challengeVersionId": str(row["challenge_version_id"]),
        "position": row["position"],
        "weight": str(row["weight"]),
        "mandatory": row["mandatory"],
    }


def describe_assessment(
    row: dict[str, Any],
    items: list[dict[str, Any]],
    warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    threshold = row["passing_threshold_percent"]
    return {
        "id": str(row["id"]),
        "title": row["title"],
        "status": row["status"],
        "durationSeconds": row["duration_seconds"],
        "passingThresholdPercent": str(threshold) if threshold is not None else None,
        "randomizeOrder": row["randomize_order"],
        "toolsPolicy": row["tools_policy"],
        "documentationPolicy": row["documentation_policy"],
        "version": row["version"],
        "items": [describe_item(item) for item in items],
        "warnings": warnings or [],
    }


def _prerequisite_warnings(session: Session, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    present = {item["challenge_version_id"] for item in items}
    warnings: list[dict[str, Any]] = []
    for item in items:
        for row in session.execute(
            text(
                """
                SELECT prerequisite_version_id FROM challenge_prerequisites
                WHERE challenge_version_id = :id
                ORDER BY prerequisite_version_id
                """
            ),
            {"id": item["challenge_version_id"]},
        ).mappings():
            prerequisite_id = row["prerequisite_version_id"]
            if prerequisite_id not in present:
                warnings.append(
                    {
                        "code": "missing_prerequisite",
                        "challengeVersionId": str(item["challenge_version_id"]),
                        "prerequisiteVersionId": str(prerequisite_id),
                    }
                )
    return warnings


def _described(session: Session, row: dict[str, Any]) -> dict[str, Any]:
    items = _items(session, row["id"])
    return describe_assessment(row, items, _prerequisite_warnings(session, items))


def _items(session: Session, assessment_id: UUID) -> list[dict[str, Any]]:
    rows = session.execute(
        text("SELECT * FROM assessment_items WHERE assessment_id = :id ORDER BY position, id"),
        {"id": assessment_id},
    ).mappings()
    return [dict(row) for row in rows]


def list_assessments(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "assessments.read")
    rows = session.execute(text("SELECT * FROM assessments ORDER BY created_at DESC, id DESC")).mappings()
    return {"data": [_described(session, dict(row)) for row in rows]}


def get_assessment(session: Session, principal: dict[str, Any], assessment_id: UUID) -> dict[str, Any]:
    require(principal, "assessments.read")
    row = _one(session, "SELECT * FROM assessments WHERE id = :id", {"id": assessment_id})
    if row is None:
        raise NotFound("not found")
    return _described(session, row)


_SUBMITTED_STATES = ("submitted", "evaluating", "evaluated")


def completion_counts(session: Session, principal: dict[str, Any], assessment_id: UUID) -> dict[str, Any]:
    require(principal, "assessments.monitor")
    row = _one(session, "SELECT id FROM assessments WHERE id = :id", {"id": assessment_id})
    if row is None:
        raise NotFound("not found")
    counts = {
        item["state"]: int(item["n"])
        for item in session.execute(
            text(
                """
                SELECT attempt.state, count(*) AS n
                FROM attempts AS attempt
                JOIN assignments AS assignment ON assignment.id = attempt.assignment_id
                JOIN assessment_events AS event ON event.id = assignment.event_id
                WHERE event.assessment_id = :id
                GROUP BY attempt.state
                """
            ),
            {"id": assessment_id},
        ).mappings()
    }
    submitted = sum(counts.get(state, 0) for state in _SUBMITTED_STATES)
    duration = _one(
        session,
        """
        SELECT count(*) AS n,
               avg(extract(epoch FROM (attempt.submitted_at - attempt.server_started_at))) AS average_seconds
        FROM attempts AS attempt
        JOIN assignments AS assignment ON assignment.id = attempt.assignment_id
        JOIN assessment_events AS event ON event.id = assignment.event_id
        WHERE event.assessment_id = :id
          AND attempt.state IN ('submitted', 'evaluating', 'evaluated')
          AND attempt.submitted_at IS NOT NULL
        """,
        {"id": assessment_id},
    )
    distribution = [
        {"scoreTotal": float(item["score_total"]), "count": int(item["n"])}
        for item in session.execute(
            text(
                """
                SELECT attempt.score_total, count(*) AS n
                FROM attempts AS attempt
                JOIN assignments AS assignment ON assignment.id = attempt.assignment_id
                JOIN assessment_events AS event ON event.id = assignment.event_id
                WHERE event.assessment_id = :id
                  AND attempt.score_total IS NOT NULL
                GROUP BY attempt.score_total
                ORDER BY attempt.score_total
                """
            ),
            {"id": assessment_id},
        ).mappings()
    ]
    average = None if duration is None or duration["average_seconds"] is None else float(duration["average_seconds"])
    return {
        "assessmentId": str(assessment_id),
        "submitted": submitted,
        "expired": counts.get("expired", 0),
        "cancelled": counts.get("cancelled", 0),
        "inProgress": counts.get("in_progress", 0) + counts.get("created", 0),
        "durationSeconds": {"count": 0 if duration is None else int(duration["n"]), "average": average},
        "scoreDistribution": distribution,
    }


def create_assessment(
    session: Session,
    principal: dict[str, Any],
    *,
    title: str,
    duration_seconds: int,
    passing_threshold_percent: Decimal | None,
    randomize_order: bool,
    tools_policy: str,
    documentation_policy: str,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.write")
    assessment_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO assessments (
              id, organization_id, title, status, duration_seconds, passing_threshold_percent,
              randomize_order, tools_policy, documentation_policy
            ) VALUES (
              :id, :organization_id, :title, 'draft', :duration_seconds, :passing_threshold_percent,
              :randomize_order, :tools_policy, :documentation_policy
            )
            """
        ),
        {
            "id": assessment_id,
            "organization_id": principal["organization_id"],
            "title": title,
            "duration_seconds": duration_seconds,
            "passing_threshold_percent": passing_threshold_percent,
            "randomize_order": randomize_order,
            "tools_policy": tools_policy,
            "documentation_policy": documentation_policy,
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.create",
        resource_type="assessment",
        resource_id=str(assessment_id),
        correlation_id=correlation_id,
    )
    return get_assessment(session, principal, assessment_id)


def patch_assessment(
    session: Session,
    principal: dict[str, Any],
    assessment_id: UUID,
    *,
    version: int,
    title: str | None,
    duration_seconds: int | None,
    passing_threshold_percent: Decimal | None,
    threshold_set: bool,
    randomize_order: bool | None,
    tools_policy: str | None,
    documentation_policy: str | None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.write")
    row = _one(session, "SELECT * FROM assessments WHERE id = :id", {"id": assessment_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] != "draft":
        raise Conflict("only a draft template can be changed")
    if row["version"] != version:
        raise Conflict("version conflict")
    session.execute(
        text(
            """
            UPDATE assessments SET
              title = COALESCE(:title, title),
              duration_seconds = COALESCE(:duration_seconds, duration_seconds),
              passing_threshold_percent = CASE WHEN :threshold_set THEN :passing_threshold_percent ELSE passing_threshold_percent END,
              randomize_order = COALESCE(:randomize_order, randomize_order),
              tools_policy = COALESCE(:tools_policy, tools_policy),
              documentation_policy = COALESCE(:documentation_policy, documentation_policy),
              version = version + 1,
              updated_at = now()
            WHERE id = :id
            """
        ),
        {
            "id": assessment_id,
            "title": title,
            "duration_seconds": duration_seconds,
            "threshold_set": threshold_set,
            "passing_threshold_percent": passing_threshold_percent,
            "randomize_order": randomize_order,
            "tools_policy": tools_policy,
            "documentation_policy": documentation_policy,
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.update",
        resource_type="assessment",
        resource_id=str(assessment_id),
        correlation_id=correlation_id,
    )
    return get_assessment(session, principal, assessment_id)


def add_item(
    session: Session,
    principal: dict[str, Any],
    assessment_id: UUID,
    *,
    challenge_version_id: UUID,
    weight: Decimal,
    mandatory: bool,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.write")
    if weight <= 0:
        raise ValidationFailed("weight must be greater than 0")
    row = _one(session, "SELECT * FROM assessments WHERE id = :id", {"id": assessment_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] != "draft":
        raise Conflict("only a draft template can accept items")
    version = _one(session, "SELECT id, state FROM challenge_versions WHERE id = :id", {"id": challenge_version_id})
    if version is None:
        raise NotFound("not found")
    if version["state"] != "published":
        raise ValidationFailed("only a published challenge version can be added")
    position = session.execute(
        text("SELECT COALESCE(MAX(position), 0) + 1 FROM assessment_items WHERE assessment_id = :id"),
        {"id": assessment_id},
    ).scalar_one()
    session.execute(
        text(
            """
            INSERT INTO assessment_items (
              id, assessment_id, challenge_version_id, organization_id, position, weight, mandatory
            ) VALUES (
              :id, :assessment_id, :challenge_version_id, :organization_id, :position, :weight, :mandatory
            )
            """
        ),
        {
            "id": uuid7(),
            "assessment_id": assessment_id,
            "challenge_version_id": challenge_version_id,
            "organization_id": principal["organization_id"],
            "position": position,
            "weight": weight,
            "mandatory": mandatory,
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.item_added",
        resource_type="assessment",
        resource_id=str(assessment_id),
        correlation_id=correlation_id,
    )
    return get_assessment(session, principal, assessment_id)


def describe_event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "assessmentId": str(row["assessment_id"]),
        "mode": row["mode"],
        "status": row["status"],
        "windowStart": row["window_start"].isoformat(),
        "windowEnd": row["window_end"].isoformat(),
    }


def list_events(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "assessments.read")
    if principal["candidate_id"] is not None or principal["organization_id"] is None:
        raise NotFound("not found")
    rows = session.execute(
        text(
            """
            SELECT * FROM assessment_events
            WHERE organization_id = :organization_id
            ORDER BY window_start DESC, id DESC
            LIMIT 50
            """
        ),
        {"organization_id": principal["organization_id"]},
    ).mappings()
    return {"data": [describe_event(dict(row)) for row in rows], "page": {"nextCursor": None, "limit": 50}}


def get_event(session: Session, principal: dict[str, Any], event_id: UUID) -> dict[str, Any]:
    require(principal, "assessments.read")
    row = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if row is None:
        raise NotFound("not found")
    return describe_event(row)


def list_event_assignments(session: Session, principal: dict[str, Any], event_id: UUID) -> dict[str, Any]:
    require(principal, "assessments.monitor")
    if principal["candidate_id"] is not None or principal["organization_id"] is None:
        raise NotFound("not found")
    event = _one(session, "SELECT id FROM assessment_events WHERE id = :id", {"id": event_id})
    if event is None:
        raise NotFound("not found")
    rows = session.execute(
        text(
            """
            SELECT a.id, a.candidate_id, a.status, a.accommodation_seconds, c.display_name,
                   t.id AS attempt_id, t.state AS attempt_state
            FROM assignments a
            JOIN candidates c ON c.id = a.candidate_id
            LEFT JOIN attempts t ON t.assignment_id = a.id
            WHERE a.event_id = :event_id
            ORDER BY a.created_at, a.id
            """
        ),
        {"event_id": event_id},
    ).mappings()
    return {
        "data": [
            {
                "id": str(row["id"]),
                "candidateId": str(row["candidate_id"]),
                "displayName": row["display_name"],
                "status": row["status"],
                "accommodationSeconds": int(row["accommodation_seconds"] or 0),
                "attemptId": None if row["attempt_id"] is None else str(row["attempt_id"]),
                "attemptState": row["attempt_state"],
            }
            for row in rows
        ],
        "page": {"nextCursor": None, "limit": 50},
    }


def open_event(session: Session, principal: dict[str, Any], event_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    row = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] == "open":
        return describe_event(row)
    if row["status"] not in {"draft", "scheduled"}:
        raise Conflict("only a draft or scheduled event can be opened")
    session.execute(
        text("UPDATE assessment_events SET status = 'open' WHERE id = :id AND status IN ('draft', 'scheduled')"),
        {"id": event_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.open",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
    )
    return get_event(session, principal, event_id)


def close_event(session: Session, principal: dict[str, Any], event_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    row = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] == "closed":
        return describe_event(row)
    if row["status"] != "open":
        raise Conflict("only an open event can be closed")
    session.execute(
        text("UPDATE assessment_events SET status = 'closed', updated_at = now() WHERE id = :id AND status = 'open'"),
        {"id": event_id},
    )
    retention_days = session.execute(
        text("SELECT retention_days FROM organizations WHERE id = :id"),
        {"id": principal["organization_id"]},
    ).scalar_one()
    # No period recorded means no retention date. The sweep also requires the organization to activate deletion.
    if retention_days is not None:
        _schedule_retention(session, event_id, int(retention_days))
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.close",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
    )
    return get_event(session, principal, event_id)


def _schedule_retention(session: Session, event_id: UUID, retention_days: int) -> None:
    """Move each candidate's retention date to at least now plus the organization's period."""
    session.execute(
        text(
            """
            UPDATE candidates AS candidate
            SET retention_delete_at = CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM assignments AS other_assignment
                    JOIN assessment_events AS other_event ON other_event.id = other_assignment.event_id
                    WHERE other_assignment.candidate_id = candidate.id
                      AND other_event.id <> :event_id
                      AND other_event.status = 'open'
                ) THEN
                    CASE
                        WHEN candidate.retention_delete_at IS NULL THEN NULL
                        ELSE GREATEST(
                            candidate.retention_delete_at,
                            now() + make_interval(days => :retention_days)
                        )
                    END
                ELSE GREATEST(
                    COALESCE(candidate.retention_delete_at, now() + make_interval(days => :retention_days)),
                    now() + make_interval(days => :retention_days)
                )
            END,
            updated_at = now()
            WHERE candidate.id IN (
                SELECT assignment.candidate_id FROM assignments AS assignment WHERE assignment.event_id = :event_id
            )
              AND candidate.status <> 'deleted'
            """
        ),
        {"event_id": event_id, "retention_days": retention_days},
    )


def create_event(
    session: Session,
    principal: dict[str, Any],
    *,
    challenge_version_id: UUID | None,
    assessment_id: UUID | None,
    title: str | None,
    duration_seconds: int,
    mode: str,
    window_start: datetime,
    window_end: datetime,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    if challenge_version_id is not None:
        created = create_event_with_item(
            session,
            principal,
            version_id=challenge_version_id,
            title=title or "",
            duration_seconds=duration_seconds,
            window_start=window_start,
            window_end=window_end,
            correlation_id=correlation_id,
            mode=mode,
        )
        return {**created, **get_event(session, principal, UUID(created["eventId"]))}
    assert assessment_id is not None
    row = _one(session, "SELECT * FROM assessments WHERE id = :id", {"id": assessment_id})
    if row is None:
        raise NotFound("not found")
    items = _items(session, assessment_id)
    if not items:
        raise ValidationFailed("an assessment needs at least one published challenge version")
    if row["status"] == "draft":
        session.execute(
            text("UPDATE assessments SET status = 'published', updated_at = now() WHERE id = :id"),
            {"id": assessment_id},
        )
    elif row["status"] != "published":
        raise Conflict("only a draft or published template can be scheduled")
    event_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO assessment_events (
              id, organization_id, assessment_id, mode, window_start, window_end, status
            ) VALUES (
              :id, :organization_id, :assessment_id, :mode, :window_start, :window_end, 'open'
            )
            """
        ),
        {
            "id": event_id,
            "organization_id": principal["organization_id"],
            "assessment_id": assessment_id,
            "mode": mode,
            "window_start": window_start,
            "window_end": window_end,
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.schedule",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
    )
    return {"assessmentId": str(assessment_id), "eventId": str(event_id), **get_event(session, principal, event_id)}


def cancel_event(
    session: Session,
    principal: dict[str, Any],
    event_id: UUID,
    *,
    cancel_in_progress: bool,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    row = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] == "cancelled":
        raise Conflict("the event is already cancelled")
    open_attempts = session.execute(
        text(
            """
            SELECT count(*) FROM attempts AS attempt
            JOIN assignments AS assignment ON assignment.id = attempt.assignment_id
            WHERE assignment.event_id = :id AND attempt.state = 'in_progress'
            """
        ),
        {"id": event_id},
    ).scalar_one()
    if int(open_attempts) > 0 and not cancel_in_progress:
        raise Conflict("confirm cancellation of in-progress attempts")
    session.execute(
        text("UPDATE assessment_events SET status = 'cancelled', updated_at = now() WHERE id = :id"),
        {"id": event_id},
    )
    session.execute(
        text(
            """
            UPDATE assignments
            SET status = 'cancelled', updated_at = now()
            WHERE event_id = :id AND status IN ('pending', 'invited', 'accepted')
            """
        ),
        {"id": event_id},
    )
    if cancel_in_progress:
        session.execute(
            text(
                """
                UPDATE attempts
                SET state = 'cancelled', updated_at = now()
                WHERE assignment_id IN (SELECT id FROM assignments WHERE event_id = :id)
                  AND state = 'in_progress'
                """
            ),
            {"id": event_id},
        )
        session.execute(
            text(
                """
                UPDATE assignments
                SET status = 'cancelled', updated_at = now()
                WHERE event_id = :id AND status = 'in_progress'
                """
            ),
            {"id": event_id},
        )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.cancel",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
        metadata={"cancelInProgress": cancel_in_progress},
    )
    return get_event(session, principal, event_id)


def reschedule_event(
    session: Session,
    principal: dict[str, Any],
    event_id: UUID,
    *,
    window_start: datetime,
    window_end: datetime,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    row = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if row is None:
        raise NotFound("not found")
    if row["status"] in {"cancelled", "closed"}:
        raise Conflict("a cancelled or closed event cannot be rescheduled")
    session.execute(
        text(
            """
            UPDATE assessment_events
            SET window_start = :window_start, window_end = :window_end, updated_at = now()
            WHERE id = :id
            """
        ),
        {"id": event_id, "window_start": window_start, "window_end": window_end},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assessment.reschedule",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
    )
    return get_event(session, principal, event_id)
