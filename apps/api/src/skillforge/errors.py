from typing import Any


class SkillForgeError(Exception):
    status = 400
    type = "urn:skillforge:problem:bad-request"
    title = "Bad request"

    def __init__(self, detail: str, *, errors: list[dict[str, Any]] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.errors = errors or []


class NotFound(SkillForgeError):
    status = 404
    type = "urn:skillforge:problem:not-found"
    title = "Not found"


class PermissionDenied(SkillForgeError):
    status = 403
    type = "urn:skillforge:problem:forbidden"
    title = "Forbidden"


class Conflict(SkillForgeError):
    status = 409
    type = "urn:skillforge:problem:conflict"
    title = "Conflict"


class DeadlinePassed(Conflict):
    type = "urn:skillforge:problem:deadline-passed"
    title = "Deadline passed"


class ManualScoreMissing(Conflict):
    type = "urn:skillforge:problem:manual-score-missing"
    title = "Manual score missing"


class ValidationFailed(SkillForgeError):
    status = 422
    type = "urn:skillforge:problem:validation"
    title = "Validation failed"


class PreconditionFailed(SkillForgeError):
    status = 412
    type = "urn:skillforge:problem:precondition"
    title = "Precondition failed"


class OrganizationRequired(SkillForgeError):
    status = 403
    type = "urn:skillforge:problem:organization-required"
    title = "Choose an organization"


class Unauthenticated(SkillForgeError):
    status = 401
    type = "urn:skillforge:problem:unauthenticated"
    title = "Authentication required"


class ReauthenticationRequired(SkillForgeError):
    """The session is valid but its second-factor sign-in is too old for this operation (issue #246).

    The client signs in again through /api/v1/auth/login?reauthenticate=true, which asks the identity provider
    for a fresh interactive sign-in.
    """

    status = 401
    type = "urn:skillforge:problem:reauthentication-required"
    title = "Sign in again"


class RateLimited(SkillForgeError):
    status = 429
    type = "urn:skillforge:problem:rate-limited"
    title = "Too many requests"

    def __init__(self, detail: str, *, retry_after: int) -> None:
        super().__init__(detail)
        self.retry_after = retry_after


class Unavailable(SkillForgeError):
    status = 503
    type = "urn:skillforge:problem:unavailable"
    title = "Service unavailable"


class PayloadTooLarge(SkillForgeError):
    status = 413
    type = "urn:skillforge:problem:payload-too-large"
    title = "Payload too large"


class LastAdministrator(Conflict):
    type = "urn:skillforge:problem:last-administrator"
    title = "Last administrator"


class SelfChange(Conflict):
    type = "urn:skillforge:problem:self-change"
    title = "Self change refused"


class AlreadyMember(Conflict):
    type = "urn:skillforge:problem:already-member"
    title = "Already a member"


class InvitationInvalid(NotFound):
    type = "urn:skillforge:problem:invitation-invalid"
    title = "Invitation invalid"
