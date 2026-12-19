"""Registered audit actions and the metadata keys each action may carry."""

from __future__ import annotations

ACTIONS: dict[str, frozenset[str]] = {
    "assessment.schedule": frozenset(),
    "authz.break_glass_required": frozenset(),
    "break_glass.opened": frozenset({"organizationId", "reason", "durationMinutes"}),
    "break_glass.submission_read": frozenset({"grantId"}),
    "organization.created": frozenset({"slug"}),
    "organization.suspended": frozenset(),
    "attempt.scored": frozenset(),
    "attempt.started": frozenset(),
    "attempt.submitted": frozenset(),
    "auth.login": frozenset({"method", "via"}),
    "auth.organization_switched": frozenset({"via"}),
    "auth.sessions_revoked": frozenset({"count", "reason"}),
    "candidate.create": frozenset(),
    "candidate.erased": frozenset(),
    "candidate.legal_hold_released": frozenset({"legalHold"}),
    "candidate.legal_hold_set": frozenset({"legalHold"}),
    "candidate.update": frozenset(),
    "challenge.draft": frozenset(),
    "challenge.publish": frozenset(),
    "invitation.issued": frozenset(),
    "invitation.redeemed": frozenset(),
    "member.invitation_revoked": frozenset(),
    "member.invited": frozenset({"email", "roles"}),
    "member.joined": frozenset(),
    "member.reactivated": frozenset(),
    "member.removed": frozenset(),
    "member.roles_changed": frozenset({"previous", "roles"}),
    "member.suspended": frozenset({"reason", "sessionsRevoked"}),
    "organization.settings_updated": frozenset({"fields"}),
    "position.create": frozenset(),
    "report.published": frozenset(),
}

FORBIDDEN_KEYS = frozenset({"token", "password", "secret", "correctOptionIds", "submission", "answerKey", "hiddenTests"})
