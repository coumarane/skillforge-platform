"""Pure challenge, scoring, package, and sandbox rules. No database."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from skillforge.errors import ValidationFailed

CHALLENGE_TYPES: dict[str, dict[str, Any]] = {
    "single_choice": {"strategies": {"exact_match"}, "workspace": False},
    "multiple_choice": {"strategies": {"multi_match"}, "workspace": False},
    "true_false": {"strategies": {"exact_match"}, "workspace": False},
    "free_text": {"strategies": {"manual_rubric"}, "workspace": False},
    "scenario": {"strategies": {"manual_rubric"}, "workspace": False},
    "code_completion": {"strategies": {"unit_test", "manual_rubric"}, "workspace": True},
    "programming": {"strategies": {"unit_test", "manual_rubric"}, "workspace": True},
    "code_review": {"strategies": {"manual_rubric"}, "workspace": True},
    "linux_troubleshooting": {"strategies": {"script", "manual_rubric"}, "workspace": True},
    "docker_troubleshooting": {"strategies": {"script", "manual_rubric"}, "workspace": True},
    "sql": {"strategies": {"script", "manual_rubric"}, "workspace": True},
    "kubernetes_troubleshooting": {"strategies": {"kubernetes_api", "manual_rubric"}, "workspace": True},
    "terraform": {"strategies": {"terraform_plan", "conftest", "manual_rubric"}, "workspace": True},
    "cicd": {"strategies": {"script", "manual_rubric"}, "workspace": True},
    "gitops": {"strategies": {"script", "manual_rubric"}, "workspace": True},
    "cloud_infrastructure": {"strategies": {"conftest", "manual_rubric"}, "workspace": True},
    "security_compliance": {"strategies": {"conftest", "security_scan", "manual_rubric"}, "workspace": True},
    "system_design": {"strategies": {"manual_rubric", "ai_advisory"}, "workspace": False},
    "architecture_diagram": {"strategies": {"manual_rubric", "ai_advisory"}, "workspace": False},
    "incident_response": {"strategies": {"manual_rubric", "ai_advisory"}, "workspace": False},
    "finops": {"strategies": {"manual_rubric", "ai_advisory"}, "workspace": False},
}

STRATEGY_VERSIONS = {
    "exact_match": "1",
    "multi_match": "1",
    "manual_rubric": "1",
    "unit_test": "1",
    "script": "1",
    "regex_match": "1",
    "kubernetes_api": "1",
    "terraform_plan": "1",
    "conftest": "1",
    "security_scan": "1",
    "ai_advisory": "1",
}

CONFIDENTIAL_DIRS = {"tests", "policies", "solutions", "setup"}
WORKSPACE_TRANSITIONS = {
    "requested": {"provisioning"},
    "provisioning": {"ready", "failed"},
    "ready": {"running", "failed"},
    "running": {"stopping", "expired", "failed"},
    "stopping": {"completed"},
    "expired": {"destroying"},
    "failed": {"destroying"},
    "completed": {"destroying"},
    "destroying": {"destroyed", "failed"},
    "destroyed": set(),
}


def public_projection(type_key: str, configuration: dict[str, Any]) -> dict[str, Any]:
    if type_key not in CHALLENGE_TYPES:
        raise ValidationFailed(f"unknown challenge type {type_key}")
    hidden = {"correctOptionIds", "correctBoolean", "answerKey", "hiddenTests"}
    return {key: value for key, value in configuration.items() if key not in hidden}


def score_exact(submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Decimal:
    correct = configuration.get("correctOptionIds") or []
    chosen = submission.get("optionId")
    if submission.get("value") is True:
        chosen = "true"
    if submission.get("value") is False:
        chosen = "false"
    return maximum if correct and chosen == correct[0] else Decimal("0")


def score_multi(submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Decimal:
    correct = set(configuration.get("correctOptionIds") or [])
    chosen = set(submission.get("optionIds") or [])
    if not correct:
        return Decimal("0")
    mode = configuration.get("scoring", "all_or_nothing")
    if mode == "all_or_nothing":
        return maximum if chosen == correct else Decimal("0")
    matched = len(chosen & correct)
    extra = len(chosen - correct)
    ratio = Decimal(matched) / Decimal(len(correct))
    if configuration.get("penalizeExtra"):
        ratio -= Decimal(extra) / Decimal(len(correct))
    ratio = max(Decimal("0"), min(Decimal("1"), ratio))
    return (maximum * ratio).quantize(Decimal("0.01"))


def score_trusted_result(result: dict[str, Any], maximum: Decimal) -> Decimal:
    """Official practical scores come from the trusted runner, never from a candidate file."""
    if result.get("source") == "candidate":
        return Decimal("0")
    passed = int(result.get("passed", 0))
    total = int(result.get("total", 0))
    if total <= 0:
        return Decimal("0")
    return (maximum * Decimal(passed) / Decimal(total)).quantize(Decimal("0.01"))


def advisory_suggestion(submission: dict[str, Any]) -> dict[str, Any]:
    text = str(submission.get("text") or "")
    return {
        "suggestedScore": 1 if len(text) > 40 else 0,
        "narrative": "Suggestion only. A person sets the official score.",
        "model": "skillforge-advisory-stub",
        "promptTemplate": "rubric-v1",
    }


def validate_workspace_spec(spec: dict[str, Any]) -> None:
    if spec.get("privileged"):
        raise ValidationFailed("privileged workloads are forbidden")
    if spec.get("runAsRoot"):
        raise ValidationFailed("candidate workloads must not run as root")
    mounts = [str(item) for item in spec.get("mounts", [])]
    if any("docker.sock" in mount for mount in mounts):
        raise ValidationFailed("the host Docker socket is forbidden")
    for host in spec.get("egress", []):
        if str(host).startswith("169.254.") or str(host) in {"169.254.169.254", "metadata"}:
            raise ValidationFailed("metadata and link-local egress are forbidden")


def transition_workspace(current: str, target: str) -> str:
    if target not in WORKSPACE_TRANSITIONS.get(current, set()):
        raise ValidationFailed(f"cannot move workspace from {current} to {target}")
    return target


def validate_package(root: Path) -> dict[str, Any]:
    document_path = root / "challenge.yaml"
    if not document_path.is_file():
        raise ValidationFailed("challenge.yaml is required")
    for path in root.rglob("*"):
        if ".." in path.parts:
            raise ValidationFailed("package paths must stay inside the package")
    document = yaml.safe_load(document_path.read_text())
    if not isinstance(document, dict):
        raise ValidationFailed("challenge.yaml must be a mapping")
    if document.get("apiVersion") != "skillforge.io/v1":
        raise ValidationFailed("apiVersion must be skillforge.io/v1")
    spec = document.get("spec") or {}
    type_key = spec.get("type")
    if type_key not in CHALLENGE_TYPES:
        raise ValidationFailed("spec.type is missing or unknown")
    criteria = (spec.get("evaluation") or {}).get("criteria") or []
    if not criteria:
        raise ValidationFailed("at least one criterion is required")
    allowed = CHALLENGE_TYPES[type_key]["strategies"]
    for criterion in criteria:
        if criterion.get("strategy") not in allowed:
            raise ValidationFailed(f"strategy {criterion.get('strategy')} is not allowed for {type_key}")
    return document


def confidential_relative_paths(root: Path) -> list[str]:
    blocked: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if relative.parts and relative.parts[0] in CONFIDENTIAL_DIRS:
            blocked.append(relative.as_posix())
    return sorted(blocked)
