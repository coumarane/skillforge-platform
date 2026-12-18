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
    sub.add_parser("seed-demo", help="local only: seed the demo organizations; identities JSON on stdin")
    args = parser.parse_args()
    if args.command == "seed-demo":
        seed_demo(json.load(sys.stdin))
        return
    if args.command == "validate":
        root = Path(args.path)
        validate_package(root)
        hidden = confidential_relative_paths(root)
        print(f"valid skillforge.io/v1 package; confidential files: {len(hidden)}")


def seed_demo(identities: dict[str, list[str]]) -> None:
    from skillforge.config import get_settings
    from skillforge.db import session_factory
    from skillforge.services import seed, seed_second_organization

    if get_settings().env != "local":
        raise RuntimeError("seed-demo is only for local environments")
    with session_factory()() as session:
        seeded = seed(session, {email: (pair[0], pair[1]) for email, pair in identities.items()})
        seed_second_organization(session, seeded["users"])
        session.commit()
    print(f"demo organizations seeded with {len(identities)} linked staff accounts; admin@acme.test belongs to both")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
