import argparse
import json
import sys
from pathlib import Path

from skillforge.logic import confidential_relative_paths, validate_package


def main() -> None:
    parser = argparse.ArgumentParser(prog="skillforge")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("path")
    seed_parser = sub.add_parser("seed-demo", help="local only: seed the demo organizations; identities JSON on stdin")
    seed_parser.add_argument(
        "--administrator",
        nargs="+",
        default=[],
        metavar="EMAIL[=NAME]",
        help="local only: an extra account, linked by email from the identities, made Organization Administrator in Acme",
    )
    audit = sub.add_parser("audit")
    audit_sub = audit.add_subparsers(dest="audit_command", required=True)
    verify = audit_sub.add_parser("verify")
    verify.add_argument("--organization", required=True, help="organization id, or platform")
    erasures = sub.add_parser("erasures", help="erasure ledger outside the backup boundary (issue #248)")
    erasures_sub = erasures.add_subparsers(dest="erasures_command", required=True)
    erasures_sub.add_parser("init", help="local only: create the ledger database and table if missing")
    erasures_sub.add_parser("check", help="exit 1 when the database lacks erasures the ledger records")
    erasures_sub.add_parser("reconcile", help="re-apply erasures the database lacks; run after every restore")
    erasures_sub.add_parser("sync", help="copy erasure markers the ledger does not have yet")
    args = parser.parse_args()
    if args.command == "seed-demo":
        seed_demo(json.load(sys.stdin), args.administrator)
        return
    if args.command == "validate":
        root = Path(args.path)
        validate_package(root)
        hidden = confidential_relative_paths(root)
        print(f"valid skillforge.io/v1 package; confidential files: {len(hidden)}")
        return
    if args.command == "audit" and args.audit_command == "verify":
        verify_audit(args.organization)
    if args.command == "erasures":
        erasures_command(args.erasures_command)


def erasures_command(command: str) -> None:
    """Ids and counts only on output: the ledger and the markers hold no personal data."""
    from skillforge import erasure_ledger

    if not erasure_ledger.enabled():
        raise SystemExit("SKILLFORGE_ERASURE_LEDGER_URL is not set")
    if command == "init":
        from skillforge.config import get_settings

        if get_settings().env != "local":
            raise SystemExit("erasures init is only for local environments; the operator provisions the ledger")
        erasure_ledger.create_local_database()
        erasure_ledger.ensure_schema()
        print(json.dumps({"ledger": "ready"}))
    elif command == "check":
        pending = erasure_ledger.missing()
        print(json.dumps({"pending": len(pending), "ledgerEntries": len(erasure_ledger.ledger_entries())}))
        if pending:
            raise SystemExit(1)
    elif command == "reconcile":
        try:
            counts = erasure_ledger.reconcile()
        except Exception as error:
            # Fail closed: the gate stays shut and the operator sees the failure.
            raise SystemExit(f"erasure reconciliation failed: {type(error).__name__}") from None
        print(json.dumps({**counts, "pending": 0}))
    elif command == "sync":
        print(json.dumps({"added": erasure_ledger.sync()}))


def verify_audit(organization: str) -> None:
    from uuid import UUID

    from skillforge.audit.service import verify_chain
    from skillforge.db import apply_context, session_factory

    organization_id = None if organization == "platform" else UUID(organization)
    with session_factory()() as session:
        apply_context(
            session,
            organization_id=None if organization_id is None else str(organization_id),
            user_id=None,
            candidate_id=None,
            platform_admin=organization_id is None,
        )
        result = verify_chain(session, organization_id=organization_id)
    print(json.dumps(result, default=str))
    if not result["verified"]:
        raise SystemExit(1)


def _administrator(value: str) -> tuple[str, str]:
    email, _, name = value.partition("=")
    return email, name.strip() or email.split("@")[0]


def seed_demo(identities: dict[str, list[str]], administrators: list[str] | None = None) -> None:
    from skillforge.config import get_settings
    from skillforge.db import session_factory
    from skillforge.services import seed, seed_second_organization

    if get_settings().env != "local":
        raise RuntimeError("seed-demo is only for local environments")
    with session_factory()() as session:
        seeded = seed(
            session,
            {email: (pair[0], pair[1]) for email, pair in identities.items()},
            administrators=[_administrator(value) for value in administrators or []],
        )
        seed_second_organization(session, seeded["users"])
        session.commit()
    print(f"demo organizations seeded with {len(identities)} linked staff accounts; admin@acme.test belongs to both")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
