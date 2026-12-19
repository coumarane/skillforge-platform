"""Invitation and report-published mail templates. Bodies are never logged."""

from __future__ import annotations


def invitation(*, organization_name: str, assessment_title: str, link: str) -> tuple[str, str]:
    subject = f"{organization_name}: {assessment_title}"
    body = f"{organization_name} invited you to {assessment_title}.\n\nOpen this single-use link to begin:\n{link}\n"
    return subject, body


def report_published(*, organization_name: str, assessment_title: str) -> tuple[str, str]:
    subject = f"{organization_name}: report published"
    body = f"{organization_name} published your report for {assessment_title}.\n\nSign in to view the published scores. A person decides employment outcomes.\n"
    return subject, body
