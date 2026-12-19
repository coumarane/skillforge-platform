"""The permission catalog and the system roles, as specified in SRS section 4.3.

`tests/test_authorization.py` parses that table and fails when this file disagrees with it.
"""

PERMISSIONS: dict[str, str] = {
    "platform.organizations.manage": "Create and suspend organizations",
    "platform.audit.read": "Read platform audit events",
    "org.settings.manage": "Manage organization settings",
    "org.members.manage": "Manage members",
    "org.teams.manage": "Manage teams",
    "org.branding.manage": "Manage branding",
    "org.retention.manage": "Manage retention",
    "org.audit.read": "Read organization audit events",
    "challenges.read": "Read challenges",
    "challenges.write": "Write challenge drafts",
    "challenges.publish": "Publish challenge versions",
    "challenges.solutions.read": "Read solutions for authorized challenges",
    "candidates.read": "Read candidates",
    "candidates.write": "Write candidates",
    "candidates.export": "Export candidate data",
    "candidates.delete": "Delete candidate data",
    "assessments.read": "Read assessments",
    "assessments.write": "Write assessment templates",
    "assessments.schedule": "Schedule assessment events",
    "assessments.invite": "Invite candidates",
    "assessments.monitor": "Monitor assignments",
    "assessments.score": "Score submissions",
    "reports.read": "Read reports",
    "reports.publish": "Publish reports",
    "attempts.take": "Take an assigned attempt",
    "workspaces.observe": "Observe a disclosed workspace",
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "organization_administrator": {
        "org.settings.manage",
        "org.members.manage",
        "org.teams.manage",
        "org.branding.manage",
        "org.retention.manage",
        "org.audit.read",
        "challenges.read",
        "challenges.write",
        "challenges.publish",
        "challenges.solutions.read",
        "candidates.read",
        "candidates.write",
        "candidates.export",
        "candidates.delete",
        "assessments.read",
        "assessments.write",
        "assessments.schedule",
        "assessments.invite",
        "assessments.monitor",
        "assessments.score",
        "reports.read",
        "reports.publish",
    },
    "challenge_author": {
        "challenges.read",
        "challenges.write",
        "challenges.publish",
        "challenges.solutions.read",
    },
    "recruiter": {
        "challenges.read",
        "candidates.read",
        "candidates.write",
        "assessments.read",
        "assessments.write",
        "assessments.schedule",
        "assessments.invite",
        "assessments.monitor",
        "reports.read",
        "reports.publish",
    },
    "interviewer": {
        "challenges.read",
        "challenges.solutions.read",
        "candidates.read",
        "assessments.read",
        "assessments.write",
        "assessments.schedule",
        "assessments.monitor",
        "assessments.score",
        "reports.read",
        "reports.publish",
        "workspaces.observe",
    },
    "candidate": {"attempts.take", "reports.read", "candidates.export"},
    "auditor": {"org.audit.read"},
}

# The seventh system role. It is not an organization membership role: it comes from
# platform_administrators and is added only to staff sessions. It grants no organization
# permission and no database policy reads app.platform_admin, so it carries no implicit access
# to organization or candidate content. Break-glass access is E2-06.
PLATFORM_ADMINISTRATOR_PERMISSIONS: frozenset[str] = frozenset({"platform.organizations.manage", "platform.audit.read"})

# SRS cells that grant a permission only inside a scope. The role holds the permission, and the
# named service narrows it; the declaration on the route is not enough by itself.
SCOPED_GRANTS: dict[str, dict[str, str]] = {
    "candidate": {
        "reports.read": "own published report only (services.read_report)",
        "candidates.export": "own data only (services.export_candidate)",
    },
    "interviewer": {
        "challenges.solutions.read": "versions in events the interviewer can monitor; no route reads solutions yet",
    },
}

# SRS cells with a scope that this release does not grant as a permission, because no candidate route
# needs it: a candidate reads the assigned item, assessment and own profile through the attempt view
# (attempts.take, services.candidate_view). Granting the staff permission would open staff routes.
SCOPED_NOT_GRANTED: dict[str, dict[str, str]] = {
    "candidate": {
        "challenges.read": "the assigned item is part of the attempt view",
        "assessments.read": "the assigned assessment is part of the attempt view",
        "candidates.read": "staff profile routes; a candidate reads the assigned attempt view",
    },
}
