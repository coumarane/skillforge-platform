#!/usr/bin/env python3
"""Local Compose backup and restore drill. Restores into a separate database."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local/environment.json"
PROJECT = re.compile(r"skillforge-[0-9a-f]{32}")
RESTORE_DB = "skillforge_restore_drill"


def load_state(path: Path = STATE) -> dict:
    state = json.loads(path.read_text())
    project = state.get("project", "")
    if state.get("root") != str(ROOT) or not PROJECT.fullmatch(project):
        raise ValueError("environment does not belong to this worktree")
    compose = Path(state["compose"])
    if compose.parent != path.parent:
        raise ValueError("environment does not belong to this worktree")
    return state


def source_database(state: dict) -> str:
    return state["project"].replace("-", "_")


def refuse_ordinary_database(database: str, project: str) -> None:
    if database in {"skillforge", "postgres"} or database != project.replace("-", "_"):
        raise ValueError("drill refuses an ordinary development database")
    if not PROJECT.fullmatch(project):
        raise ValueError("drill refuses an ordinary development database")


def compose(state: dict, *args: str, input_bytes: bytes | None = None) -> bytes:
    argv = [
        "docker",
        "compose",
        "--project-name",
        state["project"],
        "--file",
        state["compose"],
        *args,
    ]
    result = subprocess.run(argv, check=True, capture_output=True, input=input_bytes)
    return result.stdout


def psql(state: dict, database: str, sql: str) -> str:
    output = compose(
        state,
        "exec",
        "-T",
        "postgres",
        "psql",
        "-U",
        "skillforge",
        "-d",
        database,
        "-v",
        "ON_ERROR_STOP=1",
        "-At",
        "-c",
        sql,
    )
    return output.decode().strip()


def migrate_and_seed(state: dict, password: str, address: str) -> None:
    database = source_database(state)
    env = os.environ.copy()
    import secrets

    app_password = secrets.token_hex(24)
    env.update(
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://skillforge:{password}@{address}/{database}",
        DATABASE_URL=f"postgresql+psycopg://skillforge_app:{app_password}@{address}/{database}",
        SKILLFORGE_APP_DB_PASSWORD=app_password,
        SKILLFORGE_ENV="local",
        SKILLFORGE_EXECUTION_ENABLED="false",
    )
    python = ROOT / "apps/api/.venv/bin/python"
    subprocess.run([str(python), "-m", "alembic", "upgrade", "head"], cwd=ROOT / "apps/api", env=env, check=True)
    subprocess.run(
        [
            str(python),
            "-c",
            "import os; from skillforge.db import set_application_role_password; set_application_role_password(os.environ['SKILLFORGE_APP_DB_PASSWORD'])",
        ],
        cwd=ROOT / "apps/api",
        env=env,
        check=True,
    )
    identities = {
        email: ["https://local.skillforge.test/realms/skillforge", email]
        for email in (
            "admin@acme.test",
            "author@acme.test",
            "reviewer@acme.test",
            "interviewer@acme.test",
            "auditor@acme.test",
        )
    }
    subprocess.run(
        [str(python), "-m", "skillforge.cli", "seed-demo"],
        cwd=ROOT / "apps/api",
        env=env,
        input=json.dumps(identities),
        text=True,
        check=True,
    )


def ensure_attempt(state: dict, database: str) -> str:
    existing = psql(state, database, "SELECT id FROM attempts ORDER BY created_at LIMIT 1")
    if existing:
        return existing
    org = psql(state, database, "SELECT id FROM organizations WHERE slug = 'acme'")
    if not org:
        raise ValueError("demo organization is missing")
    candidate = str(uuid.uuid4())
    assessment = str(uuid.uuid4())
    event = str(uuid.uuid4())
    assignment = str(uuid.uuid4())
    attempt = str(uuid.uuid4())
    snapshot = json.dumps({"schemaVersion": 1, "drill": "e11-04"}, sort_keys=True)
    digest = hashlib.sha256(snapshot.encode()).hexdigest()
    psql(
        state,
        database,
        f"""
        INSERT INTO candidates (id, organization_id, email, display_name, status)
        VALUES ('{candidate}', '{org}', 'drill-candidate@acme.test', 'Drill Candidate', 'active');
        INSERT INTO assessments (id, organization_id, title, status, duration_seconds)
        VALUES ('{assessment}', '{org}', 'Backup drill assessment', 'published', 3600);
        INSERT INTO assessment_events (id, organization_id, assessment_id, mode, window_start, window_end, status)
        VALUES ('{event}', '{org}', '{assessment}', 'asynchronous', now(), now() + interval '1 day', 'open');
        INSERT INTO assignments (id, organization_id, event_id, candidate_id, status)
        VALUES ('{assignment}', '{org}', '{event}', '{candidate}', 'in_progress');
        INSERT INTO attempts (
          id, organization_id, assignment_id, candidate_id, state, snapshot, snapshot_digest,
          server_started_at, server_deadline_at
        ) VALUES (
          '{attempt}', '{org}', '{assignment}', '{candidate}', 'in_progress',
          '{snapshot}'::jsonb, '{digest}', now(), now() + interval '1 hour'
        );
        """,
    )
    return attempt


def run_drill(log_path: Path) -> dict:
    state = load_state()
    project = state["project"]
    database = source_database(state)
    refuse_ordinary_database(database, project)
    config = json.loads(Path(state["compose"]).read_text())
    password = config["services"]["postgres"]["environment"]["POSTGRES_PASSWORD"]
    sys.path.insert(0, str(ROOT / "scripts/dev"))
    import environment as envmod

    address = envmod.endpoints(state)["postgres:5432"]
    migrate_and_seed(state, password, address)
    attempt_id = ensure_attempt(state, database)
    source = psql(
        state,
        database,
        f"SELECT id || '|' || state || '|' || snapshot_digest FROM attempts WHERE id = '{attempt_id}'",
    )
    dump = compose(state, "exec", "-T", "postgres", "pg_dump", "-U", "skillforge", "-d", database, "-Fc")
    dump_path = ROOT / ".local/backup-restore-drill.dump"
    dump_path.write_bytes(dump)
    dump_digest = hashlib.sha256(dump).hexdigest()
    psql(state, "postgres", f"DROP DATABASE IF EXISTS {RESTORE_DB}")
    psql(state, "postgres", f"CREATE DATABASE {RESTORE_DB}")
    compose(
        state,
        "exec",
        "-T",
        "postgres",
        "pg_restore",
        "-U",
        "skillforge",
        "-d",
        RESTORE_DB,
        "--no-owner",
        input_bytes=dump,
    )
    restored = psql(
        state,
        RESTORE_DB,
        f"SELECT id || '|' || state || '|' || snapshot_digest FROM attempts WHERE id = '{attempt_id}'",
    )
    if restored != source or not restored.startswith(attempt_id):
        raise ValueError("restored attempt row does not match the source row")
    record = {
        "recordedAt": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "project": project,
        "sourceDatabase": database,
        "restoreDatabase": RESTORE_DB,
        "attemptId": attempt_id,
        "attemptState": source.split("|")[1],
        "snapshotDigest": source.split("|")[2],
        "dumpSha256": dump_digest,
        "productionRpoClaimed": False,
    }
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        "\n".join(
            [
                "# Local backup and restore drill",
                "",
                "This is a Phase 1 Compose drill on isolated worktree volumes. It does not claim that a production RPO has been met.",
                "",
                f"- Recorded at: `{record['recordedAt']}`",
                f"- Compose project: `{record['project']}`",
                f"- Source database: `{record['sourceDatabase']}`",
                f"- Restore database: `{record['restoreDatabase']}`",
                f"- Restored attempt id: `{record['attemptId']}`",
                f"- Restored attempt state: `{record['attemptState']}`",
                f"- Snapshot digest: `{record['snapshotDigest']}`",
                f"- Dump SHA-256: `{record['dumpSha256']}`",
                "- Production RPO claimed: no",
                "",
                "The source database was left in place. The dump was restored into a separate",
                "database on the same isolated instance, and the attempt row was read back from that restore.",
                "",
            ]
        )
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log",
        default=str(ROOT / "docs/operations/BACKUP_RESTORE_DRILL_2026-12-19.md"),
    )
    args = parser.parse_args()
    record = run_drill(Path(args.log))
    print(json.dumps({k: record[k] for k in ("attemptId", "restoreDatabase", "productionRpoClaimed")}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as error:
        raise SystemExit(f"backup restore drill failed: {type(error).__name__}") from None
