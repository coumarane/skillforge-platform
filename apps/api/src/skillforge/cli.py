import argparse
import sys
from pathlib import Path

from skillforge.logic import confidential_relative_paths, validate_package


def main() -> None:
    parser = argparse.ArgumentParser(prog="skillforge")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("path")
    args = parser.parse_args()
    if args.command == "validate":
        root = Path(args.path)
        validate_package(root)
        hidden = confidential_relative_paths(root)
        print(f"valid skillforge.io/v1 package; confidential files: {len(hidden)}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
