#!/usr/bin/env python3
"""Validate OpenAPI; a committed contract activates mandatory live drift checking."""

import argparse
import json
import sys
from pathlib import Path

from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[2]


def validate_document(document):
    def references(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "$ref" and (not isinstance(child, str) or not child.startswith("#/")):
                    raise ValueError("only internal OpenAPI references are allowed in CI")
                references(child)
        elif isinstance(value, list):
            for child in value:
                references(child)

    references(document)
    validate(document)


def check(path, required=False, live=None):
    if not path.exists():
        if required:
            raise ValueError("required canonical OpenAPI document missing")
        print("PRE-CONTRACT: no canonical document approved; schema/drift gate inactive")
        return
    document = json.loads(path.read_text())
    validate_document(document)
    if live is not None and document != live:
        raise ValueError("canonical OpenAPI document differs from live generated schema")
    print("OpenAPI schema valid" + ("; live contract matches" if live is not None else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--required", action="store_true")
    args = parser.parse_args()
    path = ROOT / "apps/api/openapi.json"
    live = None
    if path.exists():
        sys.path.insert(0, str(ROOT / "apps/api/src"))
        from skillforge.main import app

        live = app.openapi()
    check(path, args.required, live)
