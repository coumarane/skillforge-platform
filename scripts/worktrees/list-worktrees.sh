#!/usr/bin/env bash
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
git -C "$root" worktree list --porcelain
