"""Evaluation orchestrator. Timeouts, claims, and evidence rows live here."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.evaluation.strategies import get as strategy_for
from skillforge.evaluation.strategies.registry import Result
from skillforge.ids import uuid7

MANUAL_STRATEGY = "manual_rubric"
UNTRUSTED_SCORE_FIELDS = frozenset({"score", "scoreTotal", "maxScore", "max_score", "trustedResult", "trusted_result"})


def trusted_submission(draft: dict[str, Any] | None) -> dict[str, Any]:
    """Drop candidate-supplied score fields. Official scores come from the strategy only."""
    payload = dict(draft or {})
    for key in UNTRUSTED_SCORE_FIELDS:
        payload.pop(key, None)
    return payload


def _one(session: Session, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = session.execute(text(sql), params).mappings().first()
    return dict(row) if row is not None else None


def _all(session: Session, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in session.execute(text(sql), params).mappings().all()]


def _latest(session: Session, item_id: UUID, criterion_id: UUID) -> dict[str, Any] | None:
    return _one(
        session,
        """
        SELECT * FROM evaluations
        WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
        ORDER BY attempt_number DESC
        LIMIT 1
        """,
        {"item_id": item_id, "criterion_id": criterion_id},
    )


def _run(strategy: Any, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
    timeout = float(strategy.timeout_seconds)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(strategy.evaluate, submission, configuration, maximum)
        try:
            result = future.result(timeout=timeout)
        except FutureTimeout as exc:
            future.cancel()
            raise TimeoutError("strategy timed out") from exc
    if not isinstance(result, Result):
        raise RuntimeError("strategy returned an invalid result")
    encoded = json.dumps(result.evidence)
    if "correctOptionIds" in encoded:
        raise RuntimeError("evidence must not contain the answer key")
    return result


def _write_claim(
    session: Session,
    *,
    organization_id: UUID,
    item_id: UUID,
    criterion: dict[str, Any],
    strategy_key: str,
    strategy_version: str,
    official: bool,
    advisory: bool,
    attempt_number: int,
    maximum: Decimal,
) -> UUID:
    evaluation_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO evaluations (
              id, attempt_item_id, criterion_id, organization_id, strategy_key, strategy_version,
              state, official, advisory, score, max_score, evidence, attempt_number, started_at
            ) VALUES (
              :id, :item_id, :criterion_id, :organization_id, :strategy_key, :strategy_version,
              'running', :official, :advisory, NULL, :max_score, '{}'::jsonb, :attempt_number, now()
            )
            """
        ),
        {
            "id": evaluation_id,
            "item_id": item_id,
            "criterion_id": criterion["id"],
            "organization_id": organization_id,
            "strategy_key": strategy_key,
            "strategy_version": strategy_version,
            "official": official,
            "advisory": advisory,
            "max_score": maximum,
            "attempt_number": attempt_number,
        },
    )
    return evaluation_id


def _finish(
    session: Session,
    evaluation_id: UUID,
    *,
    state: str,
    score: Decimal | None,
    evidence: dict[str, Any],
) -> None:
    session.execute(
        text(
            """
            UPDATE evaluations
            SET state = :state, score = :score, evidence = CAST(:evidence AS jsonb), finished_at = now()
            WHERE id = :id
            """
        ),
        {"id": evaluation_id, "state": state, "score": score, "evidence": json.dumps(evidence)},
    )


def evaluate_criterion(
    session: Session,
    *,
    organization_id: UUID,
    item: dict[str, Any],
    criterion: dict[str, Any],
    attempt_number: int | None = None,
) -> None:
    latest = _latest(session, item["id"], criterion["id"])
    if latest is not None and latest["state"] == "succeeded":
        return
    if latest is not None and latest["state"] in {"failed", "timed_out", "cancelled"} and attempt_number is None:
        return
    strategy = strategy_for(criterion["strategy_key"])
    if strategy.key == MANUAL_STRATEGY:
        return
    next_attempt = attempt_number if attempt_number is not None else (1 if latest is None else int(latest["attempt_number"]) + 1)
    if latest is not None and latest["state"] == "running" and attempt_number is None:
        return
    maximum = Decimal(str(criterion["max_score"]))
    configuration = criterion["configuration"] or {}
    strategy.parse_config(configuration)
    evaluation_id = _write_claim(
        session,
        organization_id=organization_id,
        item_id=item["id"],
        criterion=criterion,
        strategy_key=strategy.key,
        strategy_version=strategy.version,
        official=strategy.official,
        advisory=not strategy.official,
        attempt_number=next_attempt,
        maximum=maximum,
    )
    submission = trusted_submission(item["draft"])
    try:
        result = _run(strategy, submission, configuration, maximum)
    except TimeoutError:
        _finish(session, evaluation_id, state="timed_out", score=None, evidence={"reason": "timeout"})
        return
    except Exception:
        _finish(session, evaluation_id, state="failed", score=None, evidence={"reason": "failed"})
        return
    _finish(session, evaluation_id, state="succeeded", score=result.score, evidence=result.evidence)


def evaluate_attempt(session: Session, organization_id: UUID, attempt_id: UUID) -> None:
    session.execute(
        text("UPDATE attempts SET state = 'evaluating', updated_at = now() WHERE id = :id AND state IN ('submitted', 'evaluating')"),
        {"id": attempt_id},
    )
    items = _all(session, "SELECT * FROM attempt_items WHERE attempt_id = :id", {"id": attempt_id})
    for item in items:
        criteria = _all(
            session,
            "SELECT * FROM evaluation_criteria WHERE challenge_version_id = :id",
            {"id": item["challenge_version_id"]},
        )
        for criterion in criteria:
            evaluate_criterion(session, organization_id=organization_id, item=item, criterion=criterion)


def retry_criterion(session: Session, organization_id: UUID, item_id: UUID, criterion_id: UUID) -> None:
    item = _one(session, "SELECT * FROM attempt_items WHERE id = :id", {"id": item_id})
    criterion = _one(session, "SELECT * FROM evaluation_criteria WHERE id = :id", {"id": criterion_id})
    if item is None or criterion is None:
        raise RuntimeError("retry target is missing")
    latest = _latest(session, item_id, criterion_id)
    if latest is None or latest["state"] not in {"failed", "timed_out"}:
        raise RuntimeError("only a failed or timed-out evaluation can be retried")
    evaluate_criterion(
        session,
        organization_id=organization_id,
        item=item,
        criterion=criterion,
        attempt_number=int(latest["attempt_number"]) + 1,
    )
