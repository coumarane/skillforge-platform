"""Route access declarations.

Every route depends on exactly one of `public`, `signed_in` or `requires`. The dependency carries an
`Access` record, and `tests/test_authorization.py` fails when a route has none, has two, or changes
without the expected table being updated. Handlers never check a role name: roles map to permissions
in `permissions.py`, and the declaration names the permission.

The declaration is the first check, not the only one. Services keep their own `require` calls and
scope rows to the principal (a candidate's own attempt, the active organization under RLS), so a
permission alone never reaches another tenant's or another candidate's data.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from skillforge.db import get_session
from skillforge.errors import Unauthenticated
from skillforge.permissions import PERMISSIONS
from skillforge.services import load_principal, require_any

SESSION_COOKIE = "sf_session"
ACCESS_ATTRIBUTE = "__skillforge_access__"


@dataclass(frozen=True)
class Access:
    kind: Literal["public", "signed_in", "permission"]
    permissions: tuple[str, ...] = ()
    reason: str = ""

    def describe(self) -> str:
        if self.kind == "permission":
            return " | ".join(self.permissions)
        return self.kind


def principal(request: Request, session: Session = Depends(get_session)) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise Unauthenticated("authentication required")
    loaded = load_principal(session, token)
    request.state.principal = loaded
    return loaded


def _mark(dependency: Callable[..., Any], access: Access) -> Callable[..., Any]:
    setattr(dependency, ACCESS_ATTRIBUTE, access)
    return dependency


def public(reason: str) -> Any:
    """No session needed. The reason says what protects the route instead (a token, a fixed probe answer)."""
    if not reason:
        raise ValueError("a public route must say why it is public")

    def no_session() -> None:
        return None

    return Depends(_mark(no_session, Access("public", reason=reason)))


def signed_in() -> Any:
    """Any valid session, staff or candidate, with no permission. For routes about the session itself."""

    def any_session(actor: dict[str, Any] = Depends(principal)) -> dict[str, Any]:
        return actor

    return Depends(_mark(any_session, Access("signed_in")))


def requires(*any_of: str) -> Any:
    """A session holding at least one of these permissions in its active organization or candidate scope."""
    if not any_of:
        raise ValueError("requires() needs at least one permission")
    unknown = [permission for permission in any_of if permission not in PERMISSIONS]
    if unknown:
        raise ValueError(f"unknown permission {unknown}")

    def permitted(actor: dict[str, Any] = Depends(principal)) -> dict[str, Any]:
        require_any(actor, any_of)
        return actor

    return Depends(_mark(permitted, Access("permission", permissions=tuple(any_of))))


def declared_access(dependant: Any) -> list[Access]:
    """Every Access record in a route's dependency tree."""
    found: list[Access] = []
    for dependency in dependant.dependencies:
        access = getattr(dependency.call, ACCESS_ATTRIBUTE, None)
        if access is not None:
            found.append(access)
        found.extend(declared_access(dependency))
    return found
