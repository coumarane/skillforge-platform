"""Invitation and report-published mail templates. Bodies are never logged."""

from __future__ import annotations


def invitation(
    *,
    organization_name: str,
    assessment_title: str,
    link: str,
    retention_days: int | None,
    privacy_notice_url: str = "",
) -> tuple[str, str]:
    subject = f"{organization_name}: {assessment_title}"
    lines = [
        f"{organization_name} invited you to {assessment_title}.",
        "",
        "This invitation is for a technical assessment. Your submission will be scored.",
    ]
    if retention_days:
        lines.extend(["", f"Retention period: {retention_days} days after the assessment event closes."])
    if privacy_notice_url:
        lines.extend(["", f"Privacy notice: {privacy_notice_url}"])
    lines.extend(["", "Open this single-use link to begin:", link, ""])
    return subject, "\n".join(lines)


def report_published(*, organization_name: str, assessment_title: str) -> tuple[str, str]:
    subject = f"{organization_name}: report published"
    body = f"{organization_name} published your report for {assessment_title}.\n\nSign in to view the published scores. A person decides employment outcomes.\n"
    return subject, body
