import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.challenges.types import register as register_type
from skillforge.challenges.types import unregister as unregister_type
from skillforge.challenges.types.registry import CriterionDraft, PublicEmpty
from skillforge.db import get_migration_engine
from skillforge.evaluation.service import retry_criterion
from skillforge.evaluation.strategies import register as register_strategy
from skillforge.evaluation.strategies import unregister as unregister_strategy
from skillforge.evaluation.strategies.registry import Result


class _TimeoutType:
    key = "fixture_timeout_item"
    version = "1"
    allowed_strategies = frozenset({"fixture_timeout"})
    needs_workspace = False

    def parse_config(self, payload: dict) -> PublicEmpty:
        return PublicEmpty()

    def public_projection(self, configuration: dict) -> dict:
        return {}

    def default_criteria(self, configuration: dict, rubric_max: Decimal) -> list[CriterionDraft]:
        return [CriterionDraft("fixture_timeout", rubric_max, {})]

    def authoring_payload(self, *, options: list, correct_option_ids: list[str], scoring: str, penalize_extra: bool = False) -> dict:
        return {}


class _TimeoutStrategy:
    key = "fixture_timeout"
    version = "1"
    official = True
    timeout_seconds = 0.05

    def parse_config(self, payload: dict) -> dict:
        return payload

    def evaluate(self, submission: dict, configuration: dict, maximum: Decimal) -> Result:
        time.sleep(0.3)
        return Result(score=maximum, evidence={"slept": True})


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def test_strategy_timeout_is_recorded_and_attempt_leaves_evaluating(client: TestClient) -> None:
    register_type(_TimeoutType())
    register_strategy(_TimeoutStrategy())
    try:
        login(client, "author@acme.test")
        created = client.post(
            "/api/v1/challenges",
            json={
                "slug": "timeout-item",
                "type": "fixture_timeout_item",
                "title": "Slow score",
                "instructionsMarkdown": "Wait.",
            },
        )
        assert created.status_code == 200, created.text
        version_id = created.json()["versionId"]
        published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
        assert published.status_code == 200, published.text
        login(client, "recruiter@acme.test")
        event = client.post(
            "/api/v1/events",
            json={"challengeVersionId": version_id, "title": "Timeout", "durationSeconds": 1800, **_window()},
        )
        invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "timeout@example.test"})
        client.cookies.clear()
        client.headers.pop("x-csrf-token", None)
        redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
        client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
        started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
        submitted = client.post(f"/api/v1/attempts/{started.json()['attemptId']}:submit")
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["state"] == "submitted"
        drain_evaluations()
        with get_migration_engine().begin() as connection:
            row = (
                connection.execute(
                    text(
                        """
                    SELECT e.state, e.attempt_number, e.strategy_key, e.strategy_version, e.evidence, a.state AS attempt_state
                    FROM evaluations e
                    JOIN attempt_items i ON i.id = e.attempt_item_id
                    JOIN attempts a ON a.id = i.attempt_id
                    WHERE a.id = :id
                    """
                    ),
                    {"id": started.json()["attemptId"]},
                )
                .mappings()
                .one()
            )
            type_version = connection.execute(
                text("SELECT type_version FROM challenge_versions WHERE id = :id"),
                {"id": version_id},
            ).scalar_one()
        assert row["state"] == "timed_out"
        assert row["attempt_number"] == 1
        assert row["strategy_key"] == "fixture_timeout"
        assert row["strategy_version"] == "1"
        assert row["attempt_state"] == "evaluated"
        assert "correctOptionIds" not in str(row["evidence"])
        assert type_version == "1"
    finally:
        unregister_strategy("fixture_timeout")
        unregister_type("fixture_timeout_item")


def test_retry_keeps_the_timed_out_row(client: TestClient) -> None:
    register_type(_TimeoutType())
    register_strategy(_TimeoutStrategy())
    try:
        login(client, "author@acme.test")
        created = client.post(
            "/api/v1/challenges",
            json={
                "slug": "timeout-retry",
                "type": "fixture_timeout_item",
                "title": "Slow score",
                "instructionsMarkdown": "Wait.",
            },
        )
        version_id = created.json()["versionId"]
        assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
        login(client, "recruiter@acme.test")
        event = client.post(
            "/api/v1/events",
            json={"challengeVersionId": version_id, "title": "Retry", "durationSeconds": 1800, **_window()},
        )
        invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "retry@example.test"})
        client.cookies.clear()
        client.headers.pop("x-csrf-token", None)
        redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
        client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
        started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
        attempt_id = started.json()["attemptId"]
        assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
        drain_evaluations()
        with get_migration_engine().begin() as connection:
            item = (
                connection.execute(
                    text("SELECT id, organization_id FROM attempt_items WHERE attempt_id = :id"),
                    {"id": attempt_id},
                )
                .mappings()
                .one()
            )
            criterion_id = connection.execute(
                text("SELECT criterion_id FROM evaluations WHERE attempt_item_id = :id"),
                {"id": item["id"]},
            ).scalar_one()
        from skillforge.db import apply_context, session_factory

        session = session_factory()()
        try:
            apply_context(
                session,
                organization_id=str(item["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            retry_criterion(session, item["organization_id"], item["id"], criterion_id)
            session.commit()
        finally:
            session.close()
        with get_migration_engine().begin() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT attempt_number, state FROM evaluations
                    WHERE attempt_item_id = :id ORDER BY attempt_number
                    """
                ),
                {"id": item["id"]},
            ).all()
        assert [(row[0], row[1]) for row in rows] == [(1, "timed_out"), (2, "timed_out")]
    finally:
        unregister_strategy("fixture_timeout")
        unregister_type("fixture_timeout_item")
